import json
import unicodedata
from datetime import timedelta
from flask import g
from sqlalchemy import select, insert, update, delete
from .validation import require, choice, number, string, date_value
from .dto import body_values
from .logic import energy_expenditure, FACTORS

PURPOSES = {'start':'maintain', 'muscle':'bulk', 'diet':'diet', 'habit':'maintain', 'sport':'maintain', 'recomposition':'lean_mass'}
PAIN_AREAS = ('neck','shoulder','elbow','wrist','back','hip','knee','ankle')
EQUIPMENT = ('gym','home_gym','small','bodyweight')

def settings_for(tables, db, uid):
    row = db.execute(select(tables['OnboardingProfile']).where(tables['OnboardingProfile'].c.user_id == uid)).mappings().first()
    return json.loads(row['settings']) if row and row['completed'] else {}

def normalize_term(value):
    return unicodedata.normalize('NFKC', value).strip().casefold()

def register_onboarding(app, services):
    tables = services['tables']
    table = tables['OnboardingProfile']
    auth, response, payload = (services[k] for k in ('authenticated','response','payload'))
    latest = services['latest']

    def current():
        return g.db.execute(select(table).where(table.c.user_id == g.user['user_id'])).mappings().first()

    def store(values):
        if current():
            g.db.execute(update(table).where(table.c.user_id == g.user['user_id']).values(**values))
        else:
            g.db.execute(insert(table).values(user_id=g.user['user_id'], **values))

    @app.get('/api/onboarding')
    @auth
    def get_onboarding():
        row = current()
        body, goal, activity = (latest(name, False) for name in ('BodyComposition','Goal','Activity'))
        pref, food = tables['UserFoodPreference'], tables['Food']
        restrictions = [dict(r) for r in g.db.execute(select(food.c.food_name.label('name'),pref.c.pref_type.label('type')).join(pref,pref.c.food_id==food.c.food_id).where(pref.c.user_id==g.user['user_id'],pref.c.pref_type.in_(['R','A']))).mappings()]
        return response({'completed':bool(row and row['completed']), 'settings':json.loads(row['settings']) if row else {},
                         'draft':json.loads(row['draft']) if row and row['draft'] else None, 'step':row['step'] if row else 0,
                         'body':body, 'goal':goal, 'activity':activity, 'food_restrictions':restrictions})

    @app.put('/api/onboarding/draft')
    @auth
    def save_draft():
        data = payload()
        require(set(data) == {'draft','step'}, 'draft와 step을 입력해 주세요.')
        require(isinstance(data['draft'], dict), 'draft는 객체여야 합니다.')
        try:
            encoded = json.dumps(data['draft'], ensure_ascii=False, allow_nan=False)
        except (ValueError, TypeError):
            require(False, '임시 저장 내용에 유효하지 않은 값이 있습니다.')
        require(len(encoded) <= 16000, '입력 내용이 너무 깁니다.')
        store({'draft':encoded, 'step':number(data,'step',0,11,integer=True)})
        g.db.commit()
        return response({'saved':True})

    @app.put('/api/onboarding')
    @auth
    def complete():
        data = payload()
        allowed = {'purpose','experience','equipment','days','minutes','pain_areas','body','activity_level','target_weight','end_date','food_terms','meal_pattern'}
        require(set(data) == allowed, '설정 항목을 모두 입력해 주세요.')
        purpose = choice(data,'purpose',PURPOSES)
        experience = choice(data,'experience',('beginner','intermediate','advanced'))
        equipment = choice(data,'equipment',EQUIPMENT)
        days = number(data,'days',1,7,integer=True)
        minutes = number(data,'minutes',20,120,integer=True)
        pain = data['pain_areas']
        require(isinstance(pain,list) and len(pain)<=8 and all(isinstance(x,str) and x in PAIN_AREAS for x in pain), '불편한 부위를 다시 선택해 주세요.')
        require(len(pain)==len(set(pain)), '부위가 중복되었습니다.')
        level = choice(data,'activity_level',FACTORS)
        pattern = choice(data,'meal_pattern',('three_meals','two_meals','irregular','frequent'))
        target = number(data,'target_weight',20,500)
        end = date_value(data['end_date'],'end_date')
        today = app.config['TODAY']()
        require(today<=end<=today+timedelta(days=3650), '목표일은 오늘부터 10년 이내로 설정해 주세요.')
        require(isinstance(data['body'],dict), '신체 정보를 입력해 주세요.')
        body = body_values({**data['body'],'measured_date':today.isoformat()},today)
        terms = data['food_terms']
        require(isinstance(terms,list) and len(terms)<=30, '음식 제한은 최대 30개까지 등록할 수 있습니다.')
        validated, seen = [], set()
        for item in terms:
            require(isinstance(item,dict) and set(item)=={'name','type'}, '음식 항목 형식이 올바르지 않습니다.')
            name = unicodedata.normalize('NFKC',string(item,'name',80))
            kind = choice(item,'type',('R','A'))
            key = normalize_term(name)
            require(key not in seen, '같은 음식은 한 번만 등록해 주세요.')
            seen.add(key)
            validated.append({'name':name,'type':kind})
        settings = {'purpose':purpose,'experience':experience,'equipment':equipment,'days':days,'minutes':minutes,
                    'pain_areas':pain,'food_terms':validated,'meal_pattern':pattern}
        uid = g.user['user_id']
        old = latest('BodyComposition',False)
        # Preserve historical measurements when only goals or preferences change.
        if not old or any(old.get(k)!=body[k] for k in ('height','weight','age','sex','body_fat_rate','muscle_mass')):
            g.db.execute(insert(tables['BodyComposition']).values(user_id=uid,**body))
        goal_values = dict(goal_type=PURPOSES[purpose],target_weight=target,weekly_exercise_target=days,end_date=end)
        previous = latest('Goal',False)
        if not previous or any(previous.get(k)!=v for k,v in goal_values.items()):
            g.db.execute(insert(tables['Goal']).values(user_id=uid,start_date=today,**goal_values))
        energy = energy_expenditure(body['weight'],body['height'],body['age'],body['sex'],level)
        old_activity = latest('Activity',False)
        activity = dict(activity_level=level,activity_factor=energy['activity_factor'],bmr=energy['bmr'],tdee=energy['tdee'])
        if not old_activity or any(old_activity.get(k)!=v for k,v in activity.items()):
            g.db.execute(insert(tables['Activity']).values(user_id=uid,**activity))
        store({'settings':json.dumps(settings,ensure_ascii=False),'draft':None,'step':0,'completed':True})
        # The wizard replaces restrictions; keep unrelated positive preferences.
        pref, legacy = tables['UserFoodPreference'], tables['FoodPreference']
        g.db.execute(delete(pref).where(pref.c.user_id==uid,pref.c.pref_type.in_(['R','A'])))
        g.db.execute(update(legacy).where(legacy.c.user_id==uid).values(restricted_food_id=None,allergy_food_id=None))
        g.db.execute(delete(legacy).where(legacy.c.user_id==uid,legacy.c.preferred_food_id.is_(None)))
        services['invalidate_analysis']()
        g.db.commit()
        return response({'completed':True,'settings':settings,'message':'맞춤 설정을 저장했습니다.'})
