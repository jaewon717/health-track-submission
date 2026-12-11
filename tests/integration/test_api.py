import json
import sqlite3
import time
from pathlib import Path
import bcrypt
import jwt
import pytest
from sqlalchemy import select,func
from backend.app import create_app
from backend.db import initialize
from backend.manage import seed_catalog
from backend.validation import APIError

def test_auth_hash_duplicate_login_profile(client,app,auth):
    profile=client.get('/api/users/profile',headers=auth)
    assert profile.status_code==200 and 'password_hash' not in profile.get_json()
    with app.extensions['sessions']() as session:
        user=session.execute(select(app.extensions['tables']['User'])).mappings().one()
        assert bcrypt.checkpw(b'Password123!',user['password_hash'].encode())
        assert user['password_hash']!='Password123!'
    assert client.post('/api/auth/register',json={'email':'TEST@example.com','password':'Password123!','name':'중복'}).status_code==409
    assert client.post('/api/auth/login',json={'email':'test@example.com','password':'Incorrect1'}).status_code==401

def test_logout_survives_restart(client,app,auth):
    assert client.post('/api/auth/logout',headers=auth).status_code==200
    restarted=create_app(dict(app.config))
    try: assert restarted.test_client().get('/api/users/profile',headers=auth).status_code==401
    finally: restarted.extensions['engine'].dispose()

@pytest.mark.parametrize('kind',['expired','wrong_key','no_claims','none_algorithm'])
def test_bad_tokens(client,app,auth,kind):
    claims={'sub':'1','iat':int(time.time())-100,'exp':int(time.time())+3600,'jti':'testing'}
    secret=app.config['SECRET_KEY']
    if kind=='expired': claims['exp']=int(time.time())-1
    if kind=='wrong_key': secret='wrong-key-with-at-least-thirty-two-bytes'
    if kind=='no_claims': del claims['exp']
    token=jwt.encode(claims,None if kind=='none_algorithm' else secret,algorithm='none' if kind=='none_algorithm' else 'HS256')
    assert client.get('/api/users/profile',headers={'Authorization':'Bearer '+token}).status_code==401

@pytest.mark.parametrize('path',['/api/users/profile','/api/body-composition','/api/nutrition/nutrient-goals','/api/meal-logs','/api/exercise-logs','/api/progress','/api/dashboard/summary','/api/users/mypage'])
def test_protected_reads(client,path):
    assert client.get(path).status_code==401

def test_json_errors(client,auth):
    assert client.post('/api/goals',data='{}',headers=auth).status_code==415
    assert client.post('/api/goals',data='{',content_type='application/json',headers=auth).status_code==400
    assert client.post('/api/goals',json=[],headers=auth).status_code==400
    assert client.post('/api/goals',data='x'*70000,content_type='application/json',headers=auth).status_code==413

@pytest.mark.parametrize('password',['short','abcdefgh','12345678','가'*25])
def test_password_validation(client,password):
    assert client.post('/api/auth/register',json={'email':'a@example.test','password':password,'name':'test'}).status_code==400

def test_calculations(client,prepared):
    result=client.get('/api/nutrition/recommended-calories',headers=prepared).get_json()
    assert result['tdee']==2764.15 and result['recommended_calories']==2364.15
    nutrient=client.get('/api/nutrition/nutrient-goals',headers=prepared).get_json()
    assert nutrient['protein_g']==118.4
    assert sum(nutrient[k] for k in ('protein_kcal','fat_kcal','carb_kcal'))==pytest.approx(2364.15)
    records=client.get('/api/body-composition?limit=1',headers=prepared).get_json()['records']
    assert len(records)==1 and records[0]['weight_change']==-1 and records[0]['fat_change']==-1

@pytest.mark.parametrize('path,data',[('/api/goals',{'goal_type':'diet','target_weight':68,'start_date':'2026-12-31','end_date':'2026-10-01'}),('/api/activity',{'activity_level':'invalid','bmr':1650}),('/api/activity',{'activity_level':'moderate','bmr':True}),('/api/body-composition',{'height':0,'weight':75,'body_fat_rate':20,'muscle_mass':30,'measured_date':'2026-10-13'}),('/api/body-composition',{'height':175,'weight':75,'body_fat_rate':20,'muscle_mass':30,'measured_date':'2027-10-13'}),('/api/meal-logs',{'meal_date':'2026-10-13','meal_type':'lunch','food_id':101,'amount':-1})])
def test_invalid_writes(client,auth,path,data):
    assert client.post(path,json=data,headers=auth).status_code==400

def test_preferences_transaction_and_legacy_sync(client,prepared,app):
    path='/api/food-preferences'
    assert client.post(path,json={'preferences':[{'food_id':101,'pref_type':'P'},{'food_id':102,'pref_type':'A'}]},headers=prepared).status_code==200
    assert client.post(path,json={'preferences':[{'food_id':101,'pref_type':'R'},{'food_id':99999,'pref_type':'P'}]},headers=prepared).status_code==404
    prefs=client.get('/api/users/mypage',headers=prepared).get_json()['food_preferences']
    assert prefs['preferred']==['검증용 곡류 A'] and prefs['restricted']==[]
    assert client.post(path,json={'preferences':[{'food_id':101,'pref_type':'R'}]},headers=prepared).status_code==200
    with app.extensions['sessions']() as session:
        values=session.execute(select(app.extensions['tables']['FoodPreference'])).mappings().all()
        assert len(values)==2 and any(v['restricted_food_id']==101 for v in values)
        assert not any(v['preferred_food_id']==101 for v in values)

def test_recommendations_saved(client,prepared,app):
    client.post('/api/food-preferences',json={'preferences':[{'food_id':104,'pref_type':'A'},{'food_id':106,'pref_type':'R'}]},headers=prepared)
    result=client.post('/api/meal-recommendations/generate',json={'date':'2026-10-13'},headers=prepared)
    assert result.status_code==200
    result=result.get_json()
    assert len(result['recommendation_ids'])==4
    for meal in result['meals'].values(): assert all(item['food_id'] not in (104,106) for item in meal['items'])
    with app.extensions['sessions']() as session:
        records=session.execute(select(app.extensions['tables']['MealRecommendation'])).mappings().all()
        assert len(records)==4 and all(json.loads(r['items_json']) for r in records)

def test_all_foods_excluded(client,prepared):
    client.post('/api/food-preferences',json={'preferences':[{'food_id':i,'pref_type':'A'} for i in range(101,107)]},headers=prepared)
    assert client.post('/api/meal-recommendations/generate',json={'date':'2026-10-13'},headers=prepared).status_code==404

def test_meal_and_exercise_logs(client,prepared):
    meal=client.post('/api/meal-logs',json={'meal_date':'2026-10-13','meal_type':'lunch','food_id':102,'amount':200},headers=prepared)
    assert meal.status_code==201 and meal.get_json()['calories']==278
    result=client.get('/api/meal-logs?date=2026-10-13',headers=prepared).get_json()
    assert result['total_protein']==56 and result['total_calories']==278
    exercise=client.post('/api/exercise-logs',json={'template_id':2,'duration':60,'sets':4,'reps':12,'weight':100,'exercise_date':'2026-10-13'},headers=prepared)
    assert exercise.status_code==201 and exercise.get_json()['calories_burned']==370
    assert exercise.get_json()['weight']==100
    result=client.get('/api/exercise-logs?start_date=2026-10-07&end_date=2026-10-13',headers=prepared).get_json()
    assert result['total_duration_min']==60 and result['total_calories_burned']==370
    assert result['logs'][0]['exercise_date']=='2026-10-13'
    assert client.get('/api/exercise-recommendations',headers=prepared).get_json()['goal_type']=='diet'

def test_progress_idempotence_dashboard(client,prepared,app):
    for _ in range(2):
        result=client.get('/api/progress?period=weekly',headers=prepared)
        assert result.status_code==200 and result.get_json()['weight_change']==-1
        assert result.get_json()['goal_achievement_rate']==14.29
    with app.extensions['sessions']() as session:
        assert session.execute(select(func.count()).select_from(app.extensions['tables']['ProgressAnalysis'])).scalar_one()==1
    summary=client.get('/api/dashboard/summary',headers=prepared).get_json()
    assert summary['today_exercise_count']==0 and summary['weight_change_7days']==-1
    assert summary['weekly_goal_achievement']=={'exercise':0,'nutrition':0,'calorie':0}
    client.post('/api/goals',json={'goal_type':'maintain','target_weight':74,'start_date':'2026-10-13','end_date':'2026-12-31'},headers=prepared)
    assert client.get('/api/dashboard/summary',headers=prepared).get_json()['weekly_goal_achievement']['exercise'] is None

def test_user_isolation(client,prepared):
    client.post('/api/meal-logs',json={'meal_date':'2026-10-13','meal_type':'lunch','food_id':102,'amount':200},headers=prepared)
    client.post('/api/exercise-logs',json={'template_id':1,'duration':60,'exercise_date':'2026-10-13'},headers=prepared)
    data={'email':'second@example.com','password':'Password123!','name':'다른 사용자'}
    client.post('/api/auth/register',json=data)
    other={'Authorization':'Bearer '+client.post('/api/auth/login',json=data).get_json()['access_token']}
    for path in ['/api/body-composition?user_id=1','/api/meal-logs?date=2026-10-13&user_id=1','/api/exercise-logs?date=2026-10-13','/api/progress']:
        assert client.get(path,headers=other).status_code==404
    for endpoint in ['/api/nutrition/recommended-calories','/api/dashboard/summary']:
        assert client.get(endpoint,headers=other).status_code==200
        assert client.get(endpoint,headers=other).get_json()['ready'] is False
    assert client.get('/api/users/mypage',headers=other).get_json()['body_composition'] is None

def test_db_foreign_keys_and_migration(app):
    with app.extensions['engine'].connect() as connection:
        assert connection.exec_driver_sql('PRAGMA foreign_keys').scalar()==1
        assert connection.exec_driver_sql('PRAGMA foreign_key_check').all()==[]
    initialize(app.config['DATABASE'])
    with sqlite3.connect(app.config['DATABASE']) as connection:
        assert connection.execute('PRAGMA user_version').fetchone()[0]==6
        assert connection.execute("SELECT count(*) FROM sqlite_master WHERE type='table' AND name NOT LIKE 'FoodSearch%'").fetchone()[0]==17

def test_seed_idempotent_and_collision_rollback(app):
    catalog=json.loads((Path(__file__).resolve().parents[2]/'database/demo_catalog.json').read_text())
    assert seed_catalog(app.config['DATABASE'],catalog)==(6,8)
    catalog['foods'][0]['food_name']='changed'
    with pytest.raises(APIError): seed_catalog(app.config['DATABASE'],catalog)
    with sqlite3.connect(app.config['DATABASE']) as connection:
        assert connection.execute('SELECT food_name FROM Food WHERE food_id=101').fetchone()[0]=='검증용 곡류 A'

@pytest.mark.parametrize('path',['/api/body-composition?limit=0','/api/body-composition?limit=x','/api/progress?period=no','/api/progress?period=custom','/api/exercise-logs?date=2026-10-13&start_date=2026-10-01','/api/meal-logs?date=2026-02-30'])
def test_query_validation(client,prepared,path):
    assert client.get(path,headers=prepared).status_code==400

def test_legacy_non_login_seed_account_returns_401(client,app):
    from sqlalchemy import insert
    with app.extensions['sessions'].begin() as session:
        session.execute(insert(app.extensions['tables']['User']).values(email='legacy@example.com',password_hash='!',name='이전 검증 계정'))
    result=client.post('/api/auth/login',json={'email':'legacy@example.com','password':'Password123!'})
    assert result.status_code==401
