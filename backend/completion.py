from datetime import date, timedelta
import unicodedata
import bcrypt
from flask import g, request
from sqlalchemy import select, update, delete, func, or_, case, text
from .validation import require, number, string, email_value, date_value
from .dto import body_values, patch_data, record_date
from .training import evidence_routine, summarize_exercise
from .logic import cheat_day_guidance, cheat_day_food_options, weekly_routine, quantitative_feedback


def register_completion(app, services):
    tables = services['tables']
    authenticated = services['authenticated']
    payload, response, one, rows = (services[k] for k in ('payload','response','one','rows'))
    latest, scoped = services['latest'], services['scoped']
    invalidate = services['invalidate_analysis']

    def owned(name, key, identifier):
        table = tables[name]
        return one(select(table).where(table.c[key] == identifier, table.c.user_id == g.user['user_id']), '기록이 없습니다.')

    def editable(record):
        return {key: value.isoformat() if isinstance(value, date) else value for key,value in record.items()}

    def finish_patch(name, key, identifier, values):
        table = tables[name]
        g.db.execute(update(table).where(table.c[key] == identifier, table.c.user_id == g.user['user_id']).values(**values))
        invalidate()
        g.db.commit()
        result = owned(name,key,identifier)
        if name == 'ExerciseLog': result['exercise_date'] = result.pop('exercies_date')
        return response(result)

    def remove_record(name, key, identifier):
        owned(name,key,identifier)
        table = tables[name]
        g.db.execute(delete(table).where(table.c[key] == identifier, table.c.user_id == g.user['user_id']))
        invalidate()
        g.db.commit()
        return '', 204

    @app.patch('/api/meal-logs/<int:identifier>')
    @authenticated
    def patch_meal(identifier):
        old = editable(owned('MealLog','meal_log_id',identifier))
        data = patch_data(payload(), old, {'food_id','amount','meal_date','meal_type','is_cheat_day'})
        return finish_patch('MealLog','meal_log_id',identifier,services['validated_meal'](data))

    @app.delete('/api/meal-logs/<int:identifier>')
    @authenticated
    def delete_meal(identifier):
        return remove_record('MealLog','meal_log_id',identifier)

    @app.patch('/api/exercise-logs/<int:identifier>')
    @authenticated
    def patch_exercise(identifier):
        original = owned('ExerciseLog','exercise_id',identifier)
        original['exercise_date'] = original.pop('exercies_date')
        data = patch_data(payload(), editable(original), {'template_id','duration','sets','reps','weight','exercise_date','distance','heart_rate','rir','pain','planned_sets'})
        values, _ = services['validated_exercise'](data,original)
        return finish_patch('ExerciseLog','exercise_id',identifier,values)

    @app.delete('/api/exercise-logs/<int:identifier>')
    @authenticated
    def delete_exercise(identifier):
        return remove_record('ExerciseLog','exercise_id',identifier)

    @app.patch('/api/body-composition/<int:identifier>')
    @authenticated
    def patch_body(identifier):
        old = editable(owned('BodyComposition','body_id',identifier))
        data = patch_data(payload(), old, {'height','weight','body_fat_rate','muscle_mass','age','sex','measured_date'})
        return finish_patch('BodyComposition','body_id',identifier,body_values(data,app.config['TODAY']()))

    @app.delete('/api/body-composition/<int:identifier>')
    @authenticated
    def delete_body(identifier):
        return remove_record('BodyComposition','body_id',identifier)

    @app.delete('/api/food-preferences/<int:food_id>')
    @authenticated
    def delete_preference(food_id):
        pref, legacy = tables['UserFoodPreference'], tables['FoodPreference']
        uid = g.user['user_id']
        one(select(pref).where(pref.c.user_id==uid,pref.c.food_id==food_id),'음식 선호 설정이 없습니다.')
        g.db.execute(delete(pref).where(pref.c.user_id==uid,pref.c.food_id==food_id))
        # Preserve unrelated fields in legacy rows that contain multiple preferences.
        for column in ('preferred_food_id','restricted_food_id','allergy_food_id'):
            g.db.execute(update(legacy).where(legacy.c.user_id==uid,legacy.c[column]==food_id).values(**{column:None}))
        g.db.execute(delete(legacy).where(legacy.c.user_id==uid,legacy.c.preferred_food_id.is_(None),legacy.c.restricted_food_id.is_(None),legacy.c.allergy_food_id.is_(None)))
        g.db.commit()
        return '',204

    def current_password(data):
        raw = services['password']({'password': data.get('current_password')})
        try: valid = bcrypt.checkpw(raw, (g.user['password_hash'] or '').encode())
        except ValueError: valid = False
        require(valid, '현재 비밀번호가 올바르지 않습니다.', 401)

    @app.patch('/api/users/profile')
    @authenticated
    def patch_profile():
        data=payload()
        require(bool(set(data)&{'name','email'}) and not set(data)-{'name','email','current_password'}, '수정할 이름 또는 이메일을 입력해 주세요.')
        values={}
        if 'name' in data: values['name']=string(data,'name',50)
        if 'email' in data:
            current_password(data)
            values['email']=email_value(data)
        table=tables['User']
        g.db.execute(update(table).where(table.c.user_id==g.user['user_id']).values(**values))
        if 'email' in values:
            reset=tables['PasswordReset'];g.db.execute(delete(reset).where(reset.c.user_id==g.user['user_id']))
        g.db.commit()
        return response(services['public_user'](one(select(table).where(table.c.user_id==g.user['user_id']))))

    @app.patch('/api/users/password')
    @authenticated
    def change_password():
        data=payload()
        require(not set(data)-{'current_password','new_password'}, '허용되지 않은 필드입니다.')
        current_password(data)
        raw=services['password']({'password':data.get('new_password')},True)
        require(not bcrypt.checkpw(raw,g.user['password_hash'].encode()),'현재 비밀번호와 다른 비밀번호를 입력해 주세요.')
        table=tables['User']
        changed=g.db.execute(update(table).where(table.c.user_id==g.user['user_id'],table.c.auth_version==g.user['auth_version']).values(password_hash=bcrypt.hashpw(raw,bcrypt.gensalt(app.config['BCRYPT_ROUNDS'])).decode(),auth_version=g.user['auth_version']+1))
        reset=tables['PasswordReset'];g.db.execute(delete(reset).where(reset.c.user_id==g.user['user_id']))
        require(changed.rowcount==1,'계정 상태가 변경되었습니다. 다시 로그인해 주세요.',409)
        g.db.commit()
        return response({'message':'비밀번호가 변경되었습니다. 모든 기기에서 다시 로그인해 주세요.','reauthentication_required':True})

    def search_catalog(table, name, extras=()):
        query=unicodedata.normalize('NFKC',request.args.get('query','')).strip()
        require(1<=len(query)<=100,'query는 1~100자여야 합니다.')
        values={key:request.args.get(key,default) for key,default in [('limit','20'),('page','1')]}
        require(all(v.isascii() and v.isdigit() for v in values.values()),'페이지와 limit은 정수여야 합니다.')
        limit,page=int(values['limit']),int(values['page'])
        require(1<=limit<=100 and 1<=page<=100000,'limit은 1~100, page는 1~100000 범위여야 합니다.')
        market=request.args.get('market','all')
        require(market in ('all','KR','US'),'market은 all, KR, US입니다.')
        conditions=[table.c.is_active==True]
        for index, term in enumerate(query.lower().split()):
            conditions.append(or_(*(func.lower(table.c[key]).contains(term,autoescape=True) for key in (name,*extras))))
            if table.name == 'Food' and len(term) >= 3 and term.isalnum():
                phrase='"'+term.replace('"','""')+'"'
                conditions.append(text(
                    f'food_id IN (SELECT rowid FROM FoodSearch WHERE FoodSearch MATCH :fts_term_{index})'
                ).bindparams(**{f'fts_term_{index}': phrase}))
        if 'market' in table.c and market!='all':
            conditions.append(table.c.market=='KR' if market=='KR' else or_(table.c.market=='US',table.c.source_id.like('FDC:%')))
        ordering=[case((table.c[name]==query,0),else_=1)]
        if 'market' in table.c:ordering.append(case((table.c.market=='KR',0),else_=1))
        total=g.db.execute(select(func.count()).select_from(table).where(*conditions)).scalar_one()
        items=rows(select(table).where(*conditions).order_by(*ordering,table.c[name],*table.primary_key.columns).limit(limit).offset((page-1)*limit))
        return response({'query':query,'page':page,'limit':limit,'total':total,'items':items})

    @app.get('/api/foods/search')
    @authenticated
    def search_foods():
        return search_catalog(tables['Food'],'food_name',('original_name','brand'))

    @app.get('/api/exercises/search')
    @authenticated
    def search_exercises():
        return search_catalog(tables['ExerciseTemplate'],'exercise_name',('target_muscle',))

    @app.get('/api/exercises/library')
    @authenticated
    def exercise_library():
        from .exercise_library import catalog_items, GROUPS, EQUIPMENT
        table = tables['ExerciseTemplate']
        records = rows(select(table).where(table.c.exercise_type == 'weight', table.c.is_active == True).order_by(table.c.template_id))
        items = catalog_items(records)
        log = tables['ExerciseLog']
        history = rows(select(log).where(log.c.user_id == g.user['user_id']).order_by(log.c.exercies_date.desc(), log.c.exercise_id.desc()).limit(500))
        keys = {r['template_id']:r['exercise_key'] for r in records}
        last = {}
        for row in history:
            key = keys.get(row['template_id'])
            if key and key not in last:
                last[key] = {k:row[k] for k in ('sets','reps','weight','duration','rir')}
        for item in items: item['last_record'] = last.get(item['exercise_key'])
        return response({'items':items,'total':len(items),'groups':GROUPS,'equipment':EQUIPMENT})

    @app.get('/api/nutrition/cheat-day')
    @authenticated
    def cheat_day():
        day=record_date(request.args.get('date',app.config['TODAY']().isoformat()),'date',app.config['TODAY']())
        target=services['calorie_target']()
        if not target['ready']:
            return response({'ready':False,'missing_fields':target['missing_fields'],'message':target['message'],'allowed_calories_min':None,'allowed_calories_max':None,'warnings':[]})
        meals=services['meal_rows'](day-timedelta(days=6),day)
        dates={m['meal_date'] for m in meals if m['is_cheat_day']}
        intake=sum(m['calories'] for m in meals if m['meal_date']==day)
        return response({'ready':True,'date':day,'protein_target_g':services['nutrient_target']()['protein_g'],'guidance':['단백질 목표를 유지하고 식사량을 기록해 주세요.','하루 허용 열량은 이미 먹은 식사를 포함한 총량입니다.'],**cheat_day_guidance(target['tdee'],intake,len(dates),day in dates)})

    @app.get('/api/nutrition/cheat-day/foods')
    @authenticated
    def cheat_day_foods():
        day=record_date(request.args.get('date',app.config['TODAY']().isoformat()),'date',app.config['TODAY']())
        target=services['calorie_target']()
        result={'date':day,'recommended_foods':[],'selection_rule':'100g 기준 열량이 남은 허용량 이내인 음식 중 선택합니다. 음식별 원재료 알레르기는 별도로 확인해야 합니다.'}
        if not target['ready']:
            return response({**result,'ready':False,'missing_fields':target['missing_fields'],'message':target['message']})
        meals=services['meal_rows'](day,day)
        intake=round(sum(meal['calories'] for meal in meals),2)
        maximum=round(target['tdee']*1.15,2)
        remaining=round(max(0,maximum-intake),2)
        result.update(ready=True,cheat_day_recorded=any(meal['is_cheat_day'] for meal in meals),
                      allowed_calories_max=maximum,calories_intake=intake,remaining_calories=remaining)
        if not result['cheat_day_recorded']:
            return response({**result,'message':'먼저 해당 날짜에 치트데이 식사를 기록해 주세요.'})
        if remaining<40:
            return response({**result,'message':'오늘의 허용 열량이 남아 있지 않습니다.'})
        food=tables['Food']
        catalog=rows(select(food.c.food_id,food.c.food_name,food.c.calories_per_100g,food.c.protein_per_100g)
                     .where(food.c.is_active==True,food.c.calories_per_100g.between(40,min(350,remaining)),food.c.protein_per_100g.is_not(None)))
        excluded=[food_id for food_id,kind in services['food_prefs']().items() if kind in ('R','A')]
        choices=cheat_day_food_options(catalog,remaining,excluded)
        return response({**result,'recommended_foods':choices,
                         'message':'남은 허용 열량과 음식의 100g 영양성분을 기준으로 표시합니다.' if choices else '조건에 맞는 음식이 없습니다.'})

    @app.get('/api/exercise-recommendations/weekly')
    @authenticated
    def routine():
        goal=latest('Goal',False)
        if not goal: return response({'ready':False,'missing_fields':['goal'],'message':'목표 설정을 완료해 주세요.','schedule':[]})
        start=date_value(request.args.get('start_date',app.config['TODAY']().isoformat()),'start_date')
        require(app.config['TODAY']()-timedelta(days=6)<=start<=app.config['TODAY']()+timedelta(days=90),'루틴 시작일은 6일 전부터 90일 후까지 지정합니다.')
        from .onboarding import settings_for
        settings=settings_for(tables,g.db,g.user['user_id'])
        default_days=settings.get('days',min(7,max(1,goal['weekly_exercise_target'] or 3)))
        if settings.get('pain_areas'):
            return response({'ready':True,'goal_type':goal['goal_type'],'training_days':0,'total_duration_min':0,'schedule':[], 'warnings':['불편한 부위가 등록되어 자동 운동 추천을 보류했습니다. 상태를 확인한 뒤 목표 설정에서 변경해 주세요.'], 'guidance':'불편한 부위에 맞춘 재활 운동은 자동으로 처방하지 않습니다.'})
        days=request.args.get('days',str(default_days))
        minutes=request.args.get('session_minutes',str(settings.get('minutes',60)))
        require(days.isascii() and days.isdigit() and minutes.isascii() and minutes.isdigit(),'운동일과 시간은 정수여야 합니다.')
        require(1<=int(days)<=7 and 20<=int(minutes)<=120,'주 1~7일, 회당 20~120분 범위입니다.')
        table=tables['ExerciseTemplate']
        templates=rows(select(table).where(table.c.goal_type==goal['goal_type'],table.c.is_active==True).order_by(table.c.template_id))
        history=services['exercise_rows'](app.config['TODAY']()-timedelta(days=90),app.config['TODAY']())
        if any(t.get('exercise_key') for t in templates):
            plan=evidence_routine(templates,goal['goal_type'],start,app.config['TODAY'](),int(days),int(minutes),request.args.get('experience',settings.get('experience','beginner')),request.args.get('equipment',settings.get('equipment','gym')),history)
        else:
            if settings and (settings.get('equipment')!='gym' or int(days)>5):
                return response({'ready':True,'goal_type':goal['goal_type'],'training_days':0,'total_duration_min':0,'schedule':[], 'warnings':['선택한 환경에 맞는 운동 카탈로그가 필요합니다.'], 'guidance':''})
            plan=weekly_routine(templates,goal['goal_type'],start,int(days),int(minutes))
            plan['warnings']=['확장 운동 카탈로그 미설치: 일반 예시 루틴입니다. seed-domestic을 실행해 주세요.']
        return response({'ready':True,**plan})

    @app.get('/api/reports/weekly')
    @authenticated
    def weekly_report():
        end=record_date(request.args.get('end_date',app.config['TODAY']().isoformat()),'end_date',app.config['TODAY']())
        start=end-timedelta(days=6)
        meals=services['meal_rows'](start,end)
        exercises=services['exercise_rows'](start,end)
        bodies=services['body_rows'](start,end)
        goal=latest('Goal',False)
        target=services['calorie_target']()
        totals={k:round(sum(m[k] for m in meals),2) for k in ('calories','carbs','protein','fat')}
        targets={k:None for k in totals}
        if target['ready']:
            nutrient=services['nutrient_target']()
            targets={'calories':round(nutrient['target_calories']*7,2),'carbs':round(nutrient['carb_g']*7,2),'protein':round(nutrient['protein_g']*7,2),'fat':round(nutrient['fat_g']*7,2)}
        exercise_target=goal['weekly_exercise_target'] if goal else None
        changes={key:round(bodies[-1][column]-bodies[0][column],2) if len(bodies)>1 and bodies[0]['measured_date']!=bodies[-1]['measured_date'] and bodies[-1][column] is not None and bodies[0][column] is not None else None for key,column in [('weight','weight'),('body_fat_rate','body_fat_rate'),('muscle_mass','muscle_mass')]}
        logged_days=len({m['meal_date'] for m in meals})
        from .volume_feedback import volume_feedback
        from .onboarding import settings_for
        table=tables['ExerciseTemplate']
        templates=rows(select(table).where(table.c.is_active==True))
        from .exercise_progress import exercise_progress
        lifts=exercise_progress(services['exercise_rows'](end-timedelta(days=89),end),end)
        volume=volume_feedback(exercises,services['exercise_rows'](start-timedelta(days=7),start-timedelta(days=1)),settings_for(tables,g.db,g.user['user_id']),goal,latest('BodyComposition',False),templates)
        return response({'ready':target['ready'],'missing_fields':target['missing_fields'],'start_date':start,'end_date':end,
                         'nutrition':{'actual':totals,'target':targets,'logged_days':logged_days,'unlogged_days':7-logged_days},
                         'exercise':{'lift_progress':lifts,'muscle_balance':volume,**summarize_exercise(exercises),'count':len({e['exercise_date'] for e in exercises}),'target_count':exercise_target,'duration_min':round(sum(e['duration'] for e in exercises),2),'calories_burned':round(sum(e['calories_burned'] for e in exercises),2)},
                         'body_changes':changes,'cheat_days':len({m['meal_date'] for m in meals if m['is_cheat_day']}),
                         'feedback':quantitative_feedback(totals,targets,len({e['exercise_date'] for e in exercises}),exercise_target),
                         'notes':['미기록일의 실제 섭취량은 알 수 없습니다. 피드백은 기록량 기준입니다.','운동 횟수는 기록이 있는 날짜 수이며 종목별 기록 수는 record_count입니다.','기간 목표는 현재 신체정보·활동량·목표의 일일 기준에 7일을 곱합니다.']})
