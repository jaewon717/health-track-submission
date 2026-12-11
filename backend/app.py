import json
import hashlib
import os
import re
import time
import uuid
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from functools import wraps
from pathlib import Path
from zoneinfo import ZoneInfo

import bcrypt
import jwt
from dotenv import load_dotenv
from flask import Flask, g, jsonify, request, send_from_directory
from sqlalchemy import select, insert, update, delete
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from werkzeug.exceptions import HTTPException

from .db import connect
from .models import build_models
from .dto import body_values, meal_values, exercise_values
from .training import exercise_metrics, summarize_exercise
from .logic import energy_expenditure, exercise_calories
from .logic import FACTORS, ADJUSTMENTS, MEALS, STRATEGIES, composition, nutrients, achievement, streak, recommend
from .validation import APIError, require, number, choice, date_value, string, email_value

ROOT = Path(__file__).resolve().parents[1]


def create_app(config=None):
    load_dotenv(ROOT / '.env')
    app = Flask(__name__)
    app.config.update(SECRET_KEY=os.getenv('JWT_SECRET'), DATABASE=os.getenv('DATABASE_PATH', str(ROOT / 'instance/healthtrack.sqlite3')), BCRYPT_ROUNDS=12, MAX_CONTENT_LENGTH=65536, TODAY=lambda: datetime.now(ZoneInfo('Asia/Seoul')).date(), PASSWORD_RESET_DEMO_MODE=os.getenv('PASSWORD_RESET_DEMO_MODE','0')=='1', FRONTEND_ORIGIN=os.getenv('FRONTEND_ORIGIN','').rstrip('/'), FRONTEND_ORIGINS=os.getenv('FRONTEND_ORIGINS',''))
    app.config.update(config or {})
    if not app.config['SECRET_KEY'] or len(app.config['SECRET_KEY'].encode()) < 32:
        raise RuntimeError('JWT_SECRET을 32바이트 이상으로 설정해야 합니다.')
    if not Path(app.config['DATABASE']).is_file():
        raise RuntimeError('먼저 python -m backend.manage init-db를 실행해야 합니다.')
    engine, tables, sessions = connect(app.config['DATABASE'])
    if 'BlacklistToken' not in tables or 'pain' not in tables['ExerciseLog'].c or 'FoodSearch' not in tables or 'IdempotencyRequest' not in tables or 'OnboardingProfile' not in tables:
        engine.dispose()
        raise RuntimeError('DB 마이그레이션이 필요합니다. init-db 명령으로 적용해 주세요.')
    app.extensions.update(engine=engine, tables=tables, sessions=sessions, models=build_models(engine))

    @app.before_request
    def open_session():
        g.db = sessions()

    @app.after_request
    def finish(response):
        response.headers['Cache-Control'] = 'no-store'
        response.headers['X-Content-Type-Options'] = 'nosniff'
        origin = request.headers.get('Origin')
        allowed_origins = {app.config['FRONTEND_ORIGIN']}
        allowed_origins.update(value.strip().rstrip('/') for value in app.config['FRONTEND_ORIGINS'].split(',') if value.strip())
        if origin and origin in allowed_origins:
            response.headers['Access-Control-Allow-Origin'] = origin
            response.headers['Access-Control-Allow-Methods'] = 'GET, POST, PUT, PATCH, DELETE, OPTIONS'
            response.headers['Access-Control-Allow-Headers'] = 'Authorization, Content-Type, Idempotency-Key'
            response.vary.add('Origin')
        return response

    @app.teardown_request
    def close_session(error):
        if 'db' in g:
            g.db.rollback()
            g.db.close()

    @app.errorhandler(APIError)
    def api_error(error):
        return jsonify(error=error.message), error.status

    @app.errorhandler(IntegrityError)
    def conflict(error):
        g.db.rollback()
        return jsonify(error='이미 등록된 값이거나 데이터 제약 조건에 맞지 않습니다.'), 409

    @app.errorhandler(SQLAlchemyError)
    def db_error(error):
        g.db.rollback()
        app.logger.error('Database operation failed: %s', type(error).__name__)
        return jsonify(error='데이터 처리 중 오류가 발생했습니다.'), 500

    @app.errorhandler(HTTPException)
    def http_error(error):
        return jsonify(error=error.description), error.code

    def payload():
        require(request.is_json, 'Content-Type: application/json이 필요합니다.', 415)
        data = request.get_json()
        require(isinstance(data, dict), 'JSON 객체가 필요합니다.')
        return data

    def rows(query):
        return [dict(row) for row in g.db.execute(query).mappings()]

    def one(query, message='데이터가 없습니다.', required=True):
        value = g.db.execute(query).mappings().first()
        if required:
            require(value is not None, message, 404)
        return dict(value) if value else None

    def scoped(name):
        table = tables[name]
        return select(table).where(table.c.user_id == g.user['user_id'])

    def latest(name, required=True):
        table = tables[name]
        order = [next(iter(table.primary_key.columns)).desc()]
        if name == 'BodyComposition':
            order = [table.c.measured_date.desc(), table.c.body_id.desc()]
        return one(scoped(name).order_by(*order).limit(1), f'{name} 정보가 필요합니다.', required)

    def save(name, data, message=None):
        table = tables[name]
        result = g.db.execute(insert(table).values(**data))
        key = next(iter(table.primary_key.columns)).name
        data = {key: result.inserted_primary_key[0], **data}
        g.db.commit()
        if message:
            data['message'] = message
        return response(data), 201

    def public_user(user):
        return {key: user[key] for key in ('user_id', 'email', 'name', 'created_at')}

    def serialize(value):
        if isinstance(value, datetime):
            return value.replace(tzinfo=timezone.utc).isoformat().replace('+00:00', 'Z')
        if isinstance(value, date):
            return value.isoformat()
        if isinstance(value, dict):
            return {k: serialize(v) for k, v in value.items()}
        if isinstance(value, (list, tuple)):
            return [serialize(v) for v in value]
        return value

    def insert_log_once(name, values, invalidate=False):
        table = tables[name]
        primary_key = next(iter(table.primary_key.columns)).name
        request_key = request.headers.get('Idempotency-Key')
        if request_key is not None:
            require(re.fullmatch(r'[A-Za-z0-9._:-]{16,128}', request_key) is not None,
                    'Idempotency-Key는 16~128자의 영문, 숫자, 점, 밑줄, 하이픈, 콜론만 사용합니다.')
        digest = hashlib.sha256(json.dumps(serialize(values), sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        dedup = tables['IdempotencyRequest']

        def previous():
            if request_key is None:
                return None
            return g.db.execute(select(dedup).where(
                dedup.c.user_id == g.user['user_id'],
                dedup.c.endpoint == name,
                dedup.c.request_key == request_key,
            )).mappings().first()

        found = previous()
        if found:
            require(found['request_hash'] == digest, '같은 Idempotency-Key에 다른 요청 내용을 사용할 수 없습니다.', 409)
            return found['record_id']
        try:
            inserted = g.db.execute(insert(table).values(**values))
            record_id = inserted.inserted_primary_key[0]
            if request_key is not None:
                g.db.execute(insert(dedup).values(
                    user_id=g.user['user_id'], endpoint=name,
                    request_key=request_key, request_hash=digest, record_id=record_id,
                ))
            if invalidate:
                invalidate_analysis()
            g.db.commit()
            return record_id
        except IntegrityError:
            g.db.rollback()
            found = previous()
            if found:
                require(found['request_hash'] == digest, '같은 Idempotency-Key에 다른 요청 내용을 사용할 수 없습니다.', 409)
                return found['record_id']
            raise

    def response(value):
        return jsonify(serialize(value))

    def authenticated(fn):
        @wraps(fn)
        def wrapped(*args, **kwargs):
            header = request.headers.get('Authorization', '').split()
            require(len(header) == 2 and header[0].lower() == 'bearer', '로그인이 필요합니다.', 401)
            try:
                claims = jwt.decode(header[1], app.config['SECRET_KEY'], algorithms=['HS256'], options={'require': ['sub', 'iat', 'exp', 'jti']})
                uid = int(claims['sub'])
                require(isinstance(claims['jti'], str), '유효하지 않은 토큰입니다.', 401)
            except (jwt.PyJWTError, ValueError, TypeError):
                raise APIError('유효하지 않거나 만료된 토큰입니다.', 401)
            block = tables['BlacklistToken']
            require(one(select(block).where(block.c.jti == claims['jti']), required=False) is None, '로그아웃된 토큰입니다.', 401)
            user = tables['User']
            g.user = one(select(user).where(user.c.user_id == uid), '사용자가 없습니다.')
            require(claims.get('ver', 0) == g.user['auth_version'], '비밀번호 변경으로 만료된 토큰입니다. 다시 로그인해 주세요.', 401)
            g.claims = claims
            return fn(*args, **kwargs)
        return wrapped

    def password(data, strong=False):
        value = data.get('password')
        require(isinstance(value, str) and 1 <= len(value.encode()) <= 72, '비밀번호는 1~72바이트여야 합니다.')
        if strong:
            require(len(value) >= 8 and re.search('[A-Za-z]', value) and re.search('[0-9]', value), '비밀번호는 영문과 숫자를 포함한 8자 이상이어야 합니다.')
        return value.encode()

    def setup_status():
        body, activity, goal = latest('BodyComposition', False), latest('Activity', False), latest('Goal', False)
        missing = []
        if not body:
            missing.append('body_composition')
        else:
            missing.extend(key for key in ('height', 'weight', 'age', 'sex') if body.get(key) is None)
        if not activity:
            missing.append('activity_level')
        if not goal:
            missing.append('goal')
        return body, activity, goal, missing

    def calorie_target():
        body, activity, goal, missing = setup_status()
        if missing:
            return {'ready': False, 'missing_fields': missing, 'message': '신체정보·활동량·목표 설정을 완료해 주세요.', 'bmr': None, 'tdee': None, 'goal_type': goal['goal_type'] if goal else None, 'activity_level': activity['activity_level'] if activity else None, 'recommended_calories': None, 'calorie_adjustment': None, 'adjustment': None}
        energy = energy_expenditure(body['weight'], body['height'], body['age'], body['sex'], activity['activity_level'])
        adjustment = ADJUSTMENTS[goal['goal_type']]
        calories = energy['tdee'] + adjustment
        require(calories > 0, '권장 칼로리를 계산할 수 없습니다.')
        return {'ready': True, 'missing_fields': [], **energy, 'source_body_id': body['body_id'], 'activity_level': activity['activity_level'], 'calorie_adjustment': f'{adjustment:+d} kcal', 'goal_type': goal['goal_type'], 'adjustment': adjustment, 'recommended_calories': round(calories, 2)}

    def nutrient_target():
        target = calorie_target()
        require(target['ready'], '신체정보·활동량·목표 설정을 완료해 주세요.', 409)
        body = latest('BodyComposition')
        return nutrients(target['recommended_calories'], body['weight'])

    def invalidate_analysis():
        g.db.execute(delete(tables['ProgressAnalysis']).where(tables['ProgressAnalysis'].c.user_id == g.user['user_id']))

    def validated_meal(data):
        values = meal_values(data, app.config['TODAY']())
        table = tables['Food']
        food = one(select(table).where(table.c.food_id == values['food_id']), '음식이 없습니다.')
        require(food['is_active'], '사용 중지된 음식입니다.', 409)
        require(all(food[k] is not None and food[k] >= 0 for k in ('calories_per_100g','carb_per_100g','protein_per_100g','fat_per_100g')), '음식 영양정보가 불완전합니다.', 409)
        return {**values, 'calories': round(food['calories_per_100g'] * values['amount'] / 100, 2)}

    def validated_exercise(data, existing=None):
        values = exercise_values(data, app.config['TODAY']())
        table = tables['ExerciseTemplate']
        template = one(select(table).where(table.c.template_id == values['template_id']), '운동 템플릿이 없습니다.')
        require(template['is_active'] and template['met_value'] is not None and template['met_value'] > 0, '유효한 운동 MET 정보가 필요합니다.', 409)
        if template['exercise_type'] == 'weight':
            require(values['sets'] is not None and values['reps'] is not None, '근력 운동에는 sets와 reps가 필요합니다.')
            require(values['planned_sets'] is None or values['sets']<=values['planned_sets'],'완료 세트는 계획 세트를 초과할 수 없습니다.')
            require(values['distance'] is None, '이동거리는 유산소 운동에만 입력합니다.')
        else:
            require(values['rir'] is None and values['planned_sets'] is None,'유산소 운동에는 RIR·계획 세트를 입력하지 않습니다.')
        body = tables['BodyComposition']
        snapshot = existing.get('body_weight_kg') if existing and existing['exercise_date'] == values['exercies_date'] else None
        if snapshot is None:
            recorded = one(scoped('BodyComposition').where(body.c.measured_date <= values['exercies_date']).order_by(body.c.measured_date.desc(),body.c.body_id.desc()).limit(1), '운동일 이전의 체성분 기록이 필요합니다.')
            snapshot = recorded['weight']
        return {**values, 'body_weight_kg': snapshot, 'calories_burned': exercise_calories(template['met_value'], snapshot, values['duration'])}, template

    def food_prefs(include_terms=True):
        prefs = {r['food_id']: r['pref_type'] for r in rows(scoped('UserFoodPreference'))}
        if include_terms:
            from .onboarding import settings_for, normalize_term
            terms = settings_for(tables, g.db, g.user['user_id']).get('food_terms', [])
            if terms:
                for food in rows(select(tables['Food'].c.food_id,tables['Food'].c.food_name)):
                    name = normalize_term(food['food_name'])
                    matches = [t['type'] for t in terms if normalize_term(t['name']) in name]
                    if matches:
                        prefs[food['food_id']] = 'A' if 'A' in matches or prefs.get(food['food_id'])=='A' else 'R'
        return prefs

    def meal_rows(start, end):
        meal, food = tables['MealLog'], tables['Food']
        query = select(meal, food.c.food_name, food.c.carb_per_100g, food.c.protein_per_100g, food.c.fat_per_100g).join(food, meal.c.food_id == food.c.food_id).where(meal.c.user_id == g.user['user_id'], meal.c.meal_date.between(start, end)).order_by(meal.c.meal_date, meal.c.meal_log_id)
        result = rows(query)
        for record in result:
            for source, dest in [('carb_per_100g', 'carbs'), ('protein_per_100g', 'protein'), ('fat_per_100g', 'fat')]:
                record[dest] = round(record.pop(source) * record['amount'] / 100, 2)
        return result

    def exercise_rows(start, end):
        log, template = tables['ExerciseLog'], tables['ExerciseTemplate']
        result = rows(select(log, template.c.exercise_name, template.c.exercise_type, template.c.met_value, template.c.exercise_key, template.c.target_muscle).join(template, log.c.template_id == template.c.template_id).where(log.c.user_id == g.user['user_id'], log.c.exercies_date.between(start, end)).order_by(log.c.exercies_date, log.c.exercise_id))
        for record in result:
            record['exercise_date'] = record.pop('exercies_date')
            body=tables['BodyComposition']
            snapshot=one(scoped('BodyComposition').where(body.c.measured_date<=record['exercise_date']).order_by(body.c.measured_date.desc(),body.c.body_id.desc()).limit(1),required=False)
            record.update(exercise_metrics(record,snapshot.get('age') if snapshot else None))
        return result

    def body_rows(start, end):
        table = tables['BodyComposition']
        return rows(scoped('BodyComposition').where(table.c.measured_date.between(start, end)).order_by(table.c.measured_date, table.c.body_id))

    def goal_rate(goal, body):
        if not goal or not body or body['measured_date'] < goal['start_date']:
            return None
        table = tables['BodyComposition']
        baseline = one(scoped('BodyComposition').where(table.c.measured_date >= goal['start_date'], table.c.measured_date <= body['measured_date']).order_by(table.c.measured_date, table.c.body_id).limit(1), required=False)
        return achievement(baseline['weight'], body['weight'], goal['target_weight']) if baseline else None

    @app.get('/health')
    def health():
        g.db.execute(select(tables['User'].c.user_id).limit(1))
        return jsonify(status='ok')

    @app.get('/')
    def frontend_index():
        return send_from_directory(ROOT / 'frontend', 'index.html')

    @app.get('/assets/<path:filename>')
    def frontend_asset(filename):
        return send_from_directory(ROOT / 'frontend' / 'assets', filename)

    @app.post('/api/auth/register')
    def register():
        data = payload()
        email, raw, name = email_value(data), password(data, True), string(data, 'name', 50)
        table = tables['User']
        require(one(select(table.c.user_id).where(table.c.email == email), required=False) is None, '이미 존재하는 이메일입니다.', 409)
        result = g.db.execute(insert(table).values(email=email, password_hash=bcrypt.hashpw(raw, bcrypt.gensalt(app.config['BCRYPT_ROUNDS'])).decode(), name=name, created_at=datetime.now(timezone.utc).replace(tzinfo=None)))
        uid = result.inserted_primary_key[0]
        g.db.commit()
        return jsonify(message='회원가입 성공', user_id=uid, email=email, name=name), 201

    @app.post('/api/auth/login')
    def login():
        data = payload()
        email, raw = email_value(data), password(data)
        table = tables['User']
        user = one(select(table).where(table.c.email == email), required=False)
        try:
            verified = user is not None and bcrypt.checkpw(raw, (user['password_hash'] or '').encode())
        except ValueError:
            verified = False
        require(verified, '이메일 또는 비밀번호가 올바르지 않습니다.', 401)
        remember=data.get('remember_me',False)
        require(type(remember) is bool,'remember_me는 true 또는 false입니다.')
        lifetime=7*86400 if remember else 3600
        now = int(time.time())
        claims = {'sub': str(user['user_id']), 'user_id': user['user_id'], 'email': user['email'], 'name': user['name'], 'iat': now, 'exp': now+lifetime, 'jti': uuid.uuid4().hex, 'ver': user['auth_version']}
        token = jwt.encode(claims, app.config['SECRET_KEY'], algorithm='HS256')
        return response({'message': '로그인 성공', 'access_token': token, 'token_type': 'Bearer', 'expires_in': lifetime, 'user': public_user(user)})

    @app.post('/api/auth/logout')
    @authenticated
    def logout():
        table = tables['BlacklistToken']
        g.db.execute(delete(table).where(table.c.expires_at < int(time.time())))
        g.db.execute(insert(table).values(jti=g.claims['jti'], expires_at=g.claims['exp'], user_id=g.user['user_id']))
        g.db.commit()
        return jsonify(message='로그아웃 성공')

    @app.get('/api/users/profile')
    @authenticated
    def profile():
        return response(public_user(g.user))

    @app.post('/api/goals')
    @authenticated
    def goals():
        data = payload()
        start, end = date_value(data.get('start_date'), 'start_date'), date_value(data.get('end_date'), 'end_date')
        require(start <= end, '시작일은 종료일보다 늦을 수 없습니다.')
        invalidate_analysis()
        return save('Goal', dict(user_id=g.user['user_id'], goal_type=choice(data, 'goal_type', ADJUSTMENTS), target_weight=number(data, 'target_weight', 20, 500), start_date=start, end_date=end, weekly_exercise_target=number(data, 'weekly_exercise_target', 1, 100, optional=True, integer=True)), '목표가 저장되었습니다.')

    @app.post('/api/activity')
    @authenticated
    def activity():
        data = payload()
        require('bmr' not in data, 'BMR은 신체정보에서 자동 계산합니다. bmr 입력을 제거해 주세요.')
        level = choice(data, 'activity_level', FACTORS)
        body = latest('BodyComposition', False)
        require(body and body.get('age') is not None and body.get('sex') is not None, '먼저 나이·성별을 포함한 신체정보를 등록해 주세요.', 409)
        energy = energy_expenditure(body['weight'], body['height'], body['age'], body['sex'], level)
        return save('Activity', dict(user_id=g.user['user_id'], activity_level=level, activity_factor=energy['activity_factor'], bmr=energy['bmr'], tdee=energy['tdee']), '활동량과 자동 계산 BMR이 저장되었습니다.')

    @app.post('/api/body-composition')
    @authenticated
    def add_body():
        values = body_values(payload(), app.config['TODAY']())
        invalidate_analysis()
        return save('BodyComposition', dict(user_id=g.user['user_id'], **values), '체성분이 저장되었습니다.')

    @app.get('/api/body-composition')
    @authenticated
    def get_body():
        value = request.args.get('limit', '6')
        require(value.isdigit() and 1 <= int(value) <= 100, 'limit은 1~100의 정수여야 합니다.')
        table = tables['BodyComposition']
        records = rows(scoped('BodyComposition').order_by(table.c.measured_date.desc(), table.c.body_id.desc()).limit(int(value)+1))
        require(records, '체성분 기록이 없습니다.', 404)
        for index, record in enumerate(records[:int(value)]):
            previous = records[index+1] if index+1 < len(records) else None
            record['changes'] = {key: round(record[key]-previous[key], 2) if previous else None for key in ('weight', 'body_fat_rate', 'muscle_mass')}
            record['weight_change'] = record['changes']['weight']
            record['fat_change'] = record['changes']['body_fat_rate']
        return response({'user_id':g.user['user_id'], 'records': records[:int(value)]})

    @app.get('/api/nutrition/recommended-calories')
    @authenticated
    def calories():
        return response(calorie_target())

    @app.get('/api/nutrition/nutrient-goals')
    @authenticated
    def nutrition():
        return response(nutrient_target())

    @app.post('/api/food-preferences')
    @authenticated
    def preferences():
        data = payload().get('preferences')
        require(isinstance(data, list) and 1 <= len(data) <= 100, 'preferences는 1~100개 항목의 배열이어야 합니다.')
        validated, seen = [], set()
        food, pref, legacy = tables['Food'], tables['UserFoodPreference'], tables['FoodPreference']
        uid = g.user['user_id']
        for item in data:
            require(isinstance(item, dict), '선호 항목은 객체여야 합니다.')
            fid, kind = number(item, 'food_id', 1, 2147483647, integer=True), choice(item, 'pref_type', ('P', 'R', 'A'))
            require(fid not in seen, 'food_id가 중복되었습니다.')
            one(select(food).where(food.c.food_id == fid), '음식이 없습니다.')
            seen.add(fid)
            validated.append((fid, kind))
        for fid, kind in validated:
            existing = one(select(pref).where(pref.c.user_id == uid, pref.c.food_id == fid), required=False)
            if existing:
                g.db.execute(update(pref).where(pref.c.user_id == uid, pref.c.food_id == fid).values(pref_type=kind))
            else:
                g.db.execute(insert(pref).values(user_id=uid, food_id=fid, pref_type=kind, created_at=datetime.now(timezone.utc).replace(tzinfo=None)))
        g.db.execute(delete(legacy).where(legacy.c.user_id == uid))
        columns = {'P':'preferred_food_id', 'R':'restricted_food_id', 'A':'allergy_food_id'}
        for record in rows(scoped('UserFoodPreference')):
            g.db.execute(insert(legacy).values(user_id=uid, **{columns[record['pref_type']]:record['food_id']}))
        g.db.commit()
        return jsonify(message='음식 선호 정보가 저장되었습니다.', saved_count=len(validated))

    @app.post('/api/meal-recommendations/generate')
    @authenticated
    def meal_recommendations():
        day = date_value(payload().get('date'))
        target = nutrient_target()
        history = tables['MealRecommendation']
        recent = rows(select(history.c.items_json, history.c.meal_type).where(
            history.c.user_id == g.user['user_id'],
            history.c.recommendation_date.between(day - timedelta(days=13), day),
        ).order_by(history.c.recommendation_id.desc()).limit(56))
        recent_uses = Counter()
        recent_meals = {}
        for record in recent:
            if not record['items_json']:
                continue
            try:
                items = json.loads(record['items_json'])
            except (TypeError, ValueError):
                continue
            if isinstance(items, list):
                recent_meals.setdefault(record['meal_type'], items)
                recent_uses.update(item['food_id'] for item in items if isinstance(item, dict) and isinstance(item.get('food_id'), int))
        recommendations = recommend(rows(select(tables['Food']).where(tables['Food'].c.is_active == True)), food_prefs(), target, recent_uses, recent_meals)
        identifiers = []
        for meal, result in recommendations.items():
            stored = g.db.execute(insert(tables['MealRecommendation']).values(user_id=g.user['user_id'], meal_type=meal, recommended_at=datetime.now(timezone.utc).replace(tzinfo=None), recommendation_date=day, total_calories=result['calories'], total_carbs=result['carbs'], total_protein=result['protein'], total_fat=result['fat'], items_json=json.dumps(result['items'], ensure_ascii=False)))
            identifiers.append(stored.inserted_primary_key[0])
        g.db.commit()
        return response({'recommendation_id':identifiers[0], 'recommendation_ids':identifiers, 'date':day, 'target_calories':target['target_calories'], 'total_calories':round(sum(m['calories'] for m in recommendations.values()),2), 'meals':recommendations,'allergy_notice':'등록한 음식 ID와 기피·알레르기 검색어에 해당하는 음식명을 제외합니다. 원재료·교차오염 여부는 제품 표시사항을 확인해 주세요.'})

    @app.post('/api/meal-logs')
    @authenticated
    def add_meal():
        values = validated_meal(payload())
        data = dict(user_id=g.user['user_id'], **values)
        record_id = insert_log_once('MealLog', data)
        return response({'meal_log_id':record_id, **data, 'message':'식단이 기록되었습니다.'}), 201

    @app.get('/api/meal-logs')
    @authenticated
    def get_meals():
        day = date_value(request.args.get('date'))
        records = meal_rows(day, day)
        require(records, '해당 날짜의 식단 기록이 없습니다.', 404)
        return response({'date':day, 'logs':records, 'total_calories':round(sum(x['calories'] for x in records), 2), 'total_carbs':round(sum(x['carbs'] for x in records),2), 'total_protein':round(sum(x['protein'] for x in records),2), 'total_fat':round(sum(x['fat'] for x in records),2)})

    @app.get('/api/exercise-recommendations')
    @authenticated
    def exercises():
        goal = latest('Goal')
        table = tables['ExerciseTemplate']
        records = rows(select(table).where(table.c.goal_type == goal['goal_type'], table.c.is_active == True).order_by(table.c.template_id))
        return response({'goal_type':goal['goal_type'], 'strategy':STRATEGIES[goal['goal_type']][0], 'recommendations':records})

    @app.post('/api/exercise-logs')
    @authenticated
    def add_exercise():
        values, template = validated_exercise(payload())
        record_id = insert_log_once('ExerciseLog', dict(user_id=g.user['user_id'], **values), invalidate=True)
        values.update(exercise_id=record_id, exercise_name=template['exercise_name'], message='운동 기록이 저장되었습니다.')
        values['exercise_date'] = values.pop('exercies_date')
        return response(values), 201

    @app.get('/api/exercise-logs')
    @authenticated
    def get_exercises():
        if 'date' in request.args:
            require('start_date' not in request.args and 'end_date' not in request.args, '날짜와 기간을 동시에 지정할 수 없습니다.')
            start = end = date_value(request.args['date'])
        else:
            start, end = date_value(request.args.get('start_date'), 'start_date'), date_value(request.args.get('end_date'), 'end_date')
        require(start <= end and (end-start).days <= 366, '조회 기간은 순서대로 최대 367일이어야 합니다.')
        records = exercise_rows(start, end)
        require(records, '해당 기간의 운동 기록이 없습니다.', 404)
        return response({'date':start if start==end else None, 'start_date':start, 'end_date':end, 'logs':records, 'summary':summarize_exercise(records), 'total_calories_burned':round(sum(x['calories_burned'] for x in records),2), 'total_duration_min':round(sum(x['duration'] for x in records),2)})

    @app.get('/api/progress')
    @authenticated
    def progress():
        requested_period=request.args.get('period','weekly')
        period = choice({'period':'monthly' if requested_period=='month' else requested_period}, 'period', ('weekly','monthly','quarterly','half_year','yearly','custom'))
        end = app.config['TODAY']()
        start = end - timedelta(days=6 if period=='weekly' else 29)
        if period in ('quarterly','half_year','yearly'):
            from calendar import monthrange
            months = {'quarterly':3,'half_year':6,'yearly':12}[period]
            index = end.year*12 + end.month - 1 - months
            year, month = divmod(index,12)
            month += 1
            start = end.replace(year=year,month=month,day=min(end.day,monthrange(year,month)[1])) + timedelta(days=1)
        if period == 'custom':
            start, end = date_value(request.args.get('start_date'), 'start_date'), date_value(request.args.get('end_date'), 'end_date')
        require(start <= end and (end-start).days <= 366, '유효한 조회 기간이 필요합니다.')
        records = body_rows(start, end)
        monthly_trend=None
        if period in ('monthly','quarterly','half_year','yearly'):
            by_day={record['measured_date']:record for record in records}
            trend=[by_day[day] for day in sorted(by_day)]
            goal=latest('Goal',False)
            weight_trend=[{'date':record['measured_date'],'weight':record['weight']} for record in trend]
            goal_trend=[{'date':record['measured_date'],'goal_achievement_rate':goal_rate(goal,record)} for record in trend]
            records=trend
            monthly_trend={'period':period,'ready':len(trend)>=2,'recorded_days':len(trend),
                           'body_trend':[{'date':r['measured_date'],'weight':r['weight'],'body_fat_rate':r['body_fat_rate'],'muscle_mass':r['muscle_mass']} for r in trend],
                           'weight_trend':weight_trend,'goal_trend':goal_trend}
            if len(trend)<2:
                return response({**monthly_trend,'period_start':start,'period_end':end,
                                 'weight_change':None,'body_fat_change':None,'muscle_change':None,'goal_achievement_rate':goal_trend[-1]['goal_achievement_rate'] if trend else None,
                                 'message':'체중 변화는 서로 다른 날짜의 기록이 2개 이상 있어야 계산됩니다.'})
        require(len(records)>=2 and records[0]['measured_date'] != records[-1]['measured_date'], '서로 다른 날짜의 체성분 기록이 2개 이상 필요합니다.', 404)
        first, last = records[0], records[-1]
        goal = latest('Goal',False)
        values = dict(user_id=g.user['user_id'], weight_change=round(last['weight']-first['weight'],2), body_fat_change=round(last['body_fat_rate']-first['body_fat_rate'],2), muscle_change=round(last['muscle_mass']-first['muscle_mass'],2), goal_achievement_rate=goal_rate(goal, last), exercise_count=len({e['exercise_date'] for e in exercise_rows(start, end)}), analysis_date=app.config['TODAY'](), period_start=start, period_end=end)
        output={**values,**monthly_trend} if monthly_trend else values
        from sqlalchemy.dialects.sqlite import insert as sqlite_insert
        table = tables['ProgressAnalysis']
        statement = sqlite_insert(table).values(**values)
        g.db.execute(statement.on_conflict_do_update(index_elements=['user_id','period_start','period_end'], set_=values))
        g.db.commit()
        return response(output)

    @app.get('/api/dashboard/summary')
    @authenticated
    def dashboard():
        today = app.config['TODAY']()
        start = today-timedelta(days=6)
        target = calorie_target()
        if not target['ready']:
            meals, exercises = meal_rows(today,today), exercise_rows(today,today)
            return response({'ready': False, 'missing_fields': target['missing_fields'], 'message': target['message'], 'today': today, 'today_calories_intake': round(sum(m['calories'] for m in meals),2), 'today_calories_burned': round(sum(e['calories_burned'] for e in exercises),2), 'today_exercise_count': len(exercises), 'weight_change_7days': None, 'recommended_calories': None, 'weekly_goal_achievement': {'exercise':None,'nutrition':None,'calorie':None}})
        nutrition, goal = nutrient_target(), latest('Goal')
        meals, exercises = meal_rows(start,today), exercise_rows(start,today)
        today_meals = [m for m in meals if m['meal_date']==today]
        today_ex = [e for e in exercises if e['exercise_date']==today]
        bodies = body_rows(start,today)
        rate = lambda actual, planned: round(min(100, actual/planned*100),2) if planned else None
        weekly = {'exercise':rate(len({e['exercise_date'] for e in exercises}), goal['weekly_exercise_target']), 'nutrition':rate(sum(m['protein'] for m in meals), nutrition['protein_g']*7), 'calorie':rate(sum(m['calories'] for m in meals), target['recommended_calories']*7)}
        return response({'ready':True, 'missing_fields':[], 'today':today, 'today_calories_intake':round(sum(m['calories'] for m in today_meals),2), 'today_calories_burned':round(sum(e['calories_burned'] for e in today_ex),2), 'today_exercise_count':len(today_ex), 'weight_change_7days':round(bodies[-1]['weight']-bodies[0]['weight'],2) if len(bodies)>=2 else None, 'recommended_calories':target['recommended_calories'], 'weekly_goal_achievement':weekly})

    @app.get('/api/users/mypage')
    @authenticated
    def mypage():
        body, goal = latest('BodyComposition', False), latest('Goal', False)
        if goal:
            goal['goal_achievement_rate'] = goal_rate(goal, body)
        food = tables['Food']
        names = {r['food_id']:r['food_name'] for r in rows(select(food.c.food_id, food.c.food_name))}
        prefs = {'preferred':[], 'restricted':[], 'allergies':[]}
        preference_items = []
        for fid, kind in food_prefs(False).items():
            prefs[{'P':'preferred', 'R':'restricted', 'A':'allergies'}[kind]].append(names[fid])
            preference_items.append({'food_id': fid, 'food_name': names[fid], 'pref_type': kind})
        exercise_dates = [r['exercies_date'] for r in rows(scoped('ExerciseLog'))]
        meal_dates = [r['meal_date'] for r in rows(scoped('MealLog'))]
        from .onboarding import settings_for
        restrictions=settings_for(tables,g.db,g.user['user_id']).get('food_terms',[])
        return response({'food_restriction_terms':restrictions,'profile':public_user(g.user), 'body_composition':body, 'goal':goal, 'food_preferences':prefs, 'food_preference_items':preference_items, 'recent_activities':{'last_exercise_date':max(exercise_dates, default=None), 'last_meal_date':max(meal_dates, default=None), 'exercise_streak_days':streak(exercise_dates, app.config['TODAY']())}})

    from .completion import register_completion
    register_completion(app, locals())
    from .account_support import register_account_support
    register_account_support(app,locals())
    from .onboarding import register_onboarding
    register_onboarding(app,locals())
    return app
