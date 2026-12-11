import json
import sqlite3
from pathlib import Path
import pytest
from sqlalchemy import select
from backend.db import initialize
from backend.manage import seed_catalog

ROOT=Path(__file__).resolve().parents[2]
BODY={'height':175,'weight':75,'body_fat_rate':20,'muscle_mass':32,'age':24,'sex':'male','measured_date':'2026-10-13'}
MEAL={'food_id':102,'amount':200,'meal_type':'lunch','meal_date':'2026-10-13','is_cheat_day':True}
EXERCISE={'template_id':1,'duration':30,'distance':3,'heart_rate':130,'exercise_date':'2026-10-13'}

def test_schema_models_and_defaults(app):
    models=app.extensions['models']
    assert hasattr(models.ExerciseLog,'distance') and hasattr(models.ExerciseLog,'heart_rate')
    assert hasattr(models.MealLog,'is_cheat_day') and hasattr(models.BodyComposition,'age')
    with sqlite3.connect(app.config['DATABASE']) as db:
        db.execute('INSERT INTO MealLog (meal_log_id) VALUES (99)')
        assert db.execute('SELECT is_cheat_day FROM MealLog WHERE meal_log_id=99').fetchone()[0]==0

@pytest.mark.parametrize('endpoint',['/api/dashboard/summary','/api/nutrition/recommended-calories','/api/reports/weekly','/api/nutrition/cheat-day','/api/exercise-recommendations/weekly'])
def test_new_member_fallback(client,auth,endpoint):
    result=client.get(endpoint,headers=auth)
    assert result.status_code==200
    assert result.json['ready'] is False and result.json['missing_fields']
    assert 'error' not in result.json

def test_bmr_recomputed_after_body_edit(client,prepared):
    original=client.get('/api/nutrition/recommended-calories',headers=prepared).json
    result=client.patch('/api/body-composition/2',json={'weight':80},headers=prepared)
    assert result.status_code==200
    new=client.get('/api/nutrition/recommended-calories',headers=prepared).json
    assert new['bmr']>original['bmr'] and new['source_body_id']==2
    assert client.post('/api/activity',json={'activity_level':'light','bmr':1},headers=prepared).status_code==400

def test_meal_patch_delete_recalculates(client,prepared):
    made=client.post('/api/meal-logs',json=MEAL,headers=prepared)
    assert made.status_code==201 and made.json['is_cheat_day'] is True
    identifier=made.json['meal_log_id']
    updated=client.patch(f'/api/meal-logs/{identifier}',json={'amount':100,'is_cheat_day':False},headers=prepared)
    assert updated.status_code==200 and updated.json['calories']==139 and updated.json['is_cheat_day'] is False
    assert client.get('/api/meal-logs?date=2026-10-13',headers=prepared).json['logs'][0]['is_cheat_day'] is False
    assert client.delete(f'/api/meal-logs/{identifier}',headers=prepared).status_code==204
    assert client.get('/api/meal-logs?date=2026-10-13',headers=prepared).status_code==404

def test_exercise_patch_snapshot_and_delete(client,prepared):
    result=client.post('/api/exercise-logs',json=EXERCISE,headers=prepared)
    assert result.status_code==201 and result.json['distance']==3 and result.json['heart_rate']==130
    identifier=result.json['exercise_id']
    client.patch('/api/body-composition/2',json={'weight':80},headers=prepared)
    updated=client.patch(f'/api/exercise-logs/{identifier}',json={'duration':60,'distance':6,'heart_rate':None},headers=prepared)
    assert updated.status_code==200
    assert updated.json['calories_burned']==444 and updated.json['body_weight_kg']==74
    assert updated.json['heart_rate'] is None
    fetched=client.get('/api/exercise-logs?date=2026-10-13',headers=prepared).json['logs'][0]
    assert fetched['distance']==6
    assert client.delete(f'/api/exercise-logs/{identifier}',headers=prepared).status_code==204

def test_body_delete_and_analysis_invalidation(client,prepared,app):
    assert client.get('/api/progress',headers=prepared).status_code==200
    assert client.delete('/api/body-composition/2',headers=prepared).status_code==204
    assert client.get('/api/progress',headers=prepared).status_code==404
    assert client.delete('/api/body-composition/1',headers=prepared).status_code==204
    assert client.get('/api/dashboard/summary',headers=prepared).json['ready'] is False
    with app.extensions['sessions']() as session:
        assert session.execute(select(app.extensions['tables']['ProgressAnalysis'])).all()==[]

def test_preference_removal_both_tables(client,prepared,app):
    client.post('/api/food-preferences',json={'preferences':[{'food_id':101,'pref_type':'A'},{'food_id':102,'pref_type':'R'}]},headers=prepared)
    assert client.delete('/api/food-preferences/101',headers=prepared).status_code==204
    prefs=client.get('/api/users/mypage',headers=prepared).json['food_preferences']
    assert prefs['allergies']==[] and len(prefs['restricted'])==1
    with app.extensions['sessions']() as session:
        assert not any(x['allergy_food_id']==101 for x in session.execute(select(app.extensions['tables']['FoodPreference'])).mappings())

def test_password_change_revokes_all_tokens(client,auth):
    credentials={'email':'test@example.com','password':'Password123!'}
    second={'Authorization':'Bearer '+client.post('/api/auth/login',json=credentials).json['access_token']}
    assert client.patch('/api/users/password',json={'current_password':'Wrong123!','new_password':'NewPassword123!'},headers=auth).status_code==401
    assert client.patch('/api/users/password',json={'current_password':'Password123!','new_password':'NewPassword123!'},headers=auth).status_code==200
    for token in (auth,second):assert client.get('/api/users/profile',headers=token).status_code==401
    assert client.post('/api/auth/login',json=credentials).status_code==401
    credentials['password']='NewPassword123!'
    assert client.post('/api/auth/login',json=credentials).status_code==200

def test_profile_update_and_email_conflict(client,auth):
    assert client.patch('/api/users/profile',json={'name':'수정 이름'},headers=auth).json['name']=='수정 이름'
    assert client.patch('/api/users/profile',json={'email':'next@example.com'},headers=auth).status_code==400
    assert client.patch('/api/users/profile',json={'email':'next@example.com','current_password':'Password123!'},headers=auth).status_code==200
    client.post('/api/auth/register',json={'email':'other@example.com','password':'Password123!','name':'다른 계정'})
    assert client.patch('/api/users/profile',json={'email':'other@example.com','current_password':'Password123!'},headers=auth).status_code==409
    assert client.get('/api/users/profile',headers=auth).json['email']=='next@example.com'

@pytest.mark.parametrize('resource', ['meal-logs','exercise-logs','body-composition'])
def test_cross_user_mutations_denied(client,prepared,resource):
    client.post('/api/meal-logs',json=MEAL,headers=prepared)
    client.post('/api/exercise-logs',json=EXERCISE,headers=prepared)
    credentials={'email':'another@example.com','password':'Password123!','name':'다른 사용자'}
    client.post('/api/auth/register',json=credentials)
    other={'Authorization':'Bearer '+client.post('/api/auth/login',json=credentials).json['access_token']}
    assert client.patch(f'/api/{resource}/1',json={'weight':1},headers=other).status_code==404
    assert client.delete(f'/api/{resource}/1',headers=other).status_code==404

@pytest.mark.parametrize('change',[{'weight':-1},{'body_fat_rate':101},{'measured_date':'2026-02-30'},{'measured_date':'2026-10-14'},{'measured_date':'1900-01-01'},{'age':17},{'age':24.5},{'sex':'invalid'}])
def test_invalid_body_post_and_patch(client,prepared,change):
    assert client.post('/api/body-composition',json={**BODY,**change},headers=prepared).status_code==400
    assert client.patch('/api/body-composition/2',json=change,headers=prepared).status_code==400

@pytest.mark.parametrize('path,body,change',[('/api/meal-logs',MEAL,{'meal_date':'2026-10-14'}),('/api/meal-logs',MEAL,{'meal_date':'1900-01-01'}),('/api/meal-logs',MEAL,{'is_cheat_day':'false'}),('/api/exercise-logs',EXERCISE,{'exercise_date':'2026-10-14'}),('/api/exercise-logs',EXERCISE,{'exercise_date':'1900-01-01'}),('/api/exercise-logs',EXERCISE,{'distance':-1}),('/api/exercise-logs',EXERCISE,{'heart_rate':300}),('/api/exercise-logs',EXERCISE,{'heart_rate':120.5})])
def test_bad_log_fields(client,prepared,path,body,change):
    assert client.post(path,json={**body,**change},headers=prepared).status_code==400

def test_cheat_dates_deduplicated(client,prepared):
    for meal_type in ('lunch','dinner'):
        client.post('/api/meal-logs',json={**MEAL,'meal_type':meal_type,'amount':10000},headers=prepared)
    result=client.get('/api/nutrition/cheat-day',headers=prepared).json
    assert result['cheat_days_last_7days']==1
    assert any(w['code']=='OVER_120_PERCENT' for w in result['warnings'])
    client.post('/api/meal-logs',json={**MEAL,'meal_date':'2026-10-12'},headers=prepared)
    result=client.get('/api/nutrition/cheat-day',headers=prepared).json
    assert result['cheat_days_last_7days']==2
    assert any(w['code']=='CHEAT_DAY_FREQUENCY' for w in result['warnings'])

def test_weekly_report_actual_and_missing_days(client,prepared):
    client.post('/api/meal-logs',json=MEAL,headers=prepared)
    client.post('/api/exercise-logs',json=EXERCISE,headers=prepared)
    result=client.get('/api/reports/weekly',headers=prepared)
    assert result.status_code==200 and result.json['ready'] is True
    report=result.json
    assert report['nutrition']['actual']['protein']==56
    assert report['nutrition']['unlogged_days']==6
    assert report['exercise']['count']==1 and report['body_changes']['weight']==-1
    assert report['cheat_days']==1 and report['feedback']
    assert client.get('/api/reports/weekly?end_date=2026-10-14',headers=prepared).status_code==400

def test_search_escape_pagination_and_auth(client,auth):
    assert client.get('/api/foods/search?query=A').status_code==401
    assert client.get('/api/foods/search?query=',headers=auth).status_code==400
    assert client.get('/api/foods/search?query=%25',headers=auth).json['total']==0
    assert client.get('/api/foods/search?query=A&limit=1',headers=auth).json['limit']==1
    assert client.get('/api/foods/search?query=A&limit=0',headers=auth).status_code==400
    assert client.get('/api/exercises/search?query=diet',headers=auth).json['total']==2


def test_full_flow_with_real_master(client,app):
    catalog=json.loads((ROOT/'database/master_catalog.json').read_text())
    assert seed_catalog(app.config['DATABASE'],catalog,deactivate_demo=True)==(7793,40)
    user={'email':'master@example.com','password':'Password123!','name':'전체 흐름'}
    assert client.post('/api/auth/register',json=user).status_code==201
    token=client.post('/api/auth/login',json=user).json['access_token']
    auth={'Authorization':'Bearer '+token}
    assert client.post('/api/body-composition',json={**BODY,'measured_date':'2026-10-07'},headers=auth).status_code==201
    assert client.post('/api/body-composition',json={**BODY,'weight':74},headers=auth).status_code==201
    assert client.post('/api/goals',json={'goal_type':'diet','target_weight':68,'start_date':'2026-10-01','end_date':'2026-12-31','weekly_exercise_target':3},headers=auth).status_code==201
    assert client.post('/api/activity',json={'activity_level':'moderate'},headers=auth).status_code==201
    foods=client.get('/api/foods/search?query=닭가슴살',headers=auth).json
    assert foods['total']>0 and foods['items'][0]['source_id'].startswith('FDC:')
    assert not any(x['is_demo'] for x in foods['items'])
    food=foods['items'][0]
    assert client.post('/api/meal-logs',json={**MEAL,'food_id':food['food_id']},headers=auth).status_code==201
    routines=client.get('/api/exercise-recommendations/weekly',headers=auth).json
    assert len(routines['schedule'])==3
    exercise=routines['schedule'][0]['exercises'][0]
    assert client.post('/api/exercise-logs',json={**EXERCISE,'template_id':exercise['template_id']},headers=auth).status_code==201
    assert client.get('/api/reports/weekly',headers=auth).json['exercise']['count']==1
    assert client.get('/api/dashboard/summary',headers=auth).json['ready'] is True
    assert client.get('/api/foods/search?query=검증용',headers=auth).json['total']==0
    assert seed_catalog(app.config['DATABASE'],catalog,deactivate_demo=True)==(7793,40)
    with sqlite3.connect(app.config['DATABASE']) as db:
        assert db.execute('PRAGMA foreign_key_check').fetchall()==[]

def test_current_schema_matches_migration_chain(tmp_path):
    direct=tmp_path/'direct.sqlite3'
    migrated=tmp_path/'migrated.sqlite3'
    with sqlite3.connect(direct) as db:db.executescript((ROOT/'database/schema_current.sql').read_text())
    initialize(migrated)
    def signature(path):
        with sqlite3.connect(path) as db:
            tables=[r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
            return {table:db.execute(f'PRAGMA table_info("{table}")').fetchall() for table in tables}
    assert signature(direct)==signature(migrated)
    initialize(direct)

def test_v1_migration_preserves_records_and_marks_demo(tmp_path):
    path=tmp_path/'v1.sqlite3'
    with sqlite3.connect(path) as db:
        db.executescript((ROOT/'database/healthtrack_schema.sql').read_text())
        db.executescript((ROOT/'database/002_backend.sql').read_text())
        db.execute('INSERT INTO "User" (user_id,email) VALUES (1,?)',('old@example.com',))
        db.execute('INSERT INTO Food (food_id,food_name) VALUES (101,?)',('검증용 곡류 A',))
        db.execute('INSERT INTO MealLog (meal_log_id,user_id,food_id,amount,calories) VALUES (1,1,101,100,200)')
        db.execute('INSERT INTO ExerciseLog (exercise_id,user_id,duration,calories_burned) VALUES (1,1,30,100)')
    initialize(path)
    initialize(path)
    with sqlite3.connect(path) as db:
        assert db.execute('PRAGMA user_version').fetchone()[0]==6
        assert db.execute('SELECT calories,is_cheat_day FROM MealLog').fetchone()==(200,0)
        assert db.execute('SELECT calories_burned,distance,heart_rate FROM ExerciseLog').fetchone()==(100,None,None)
        assert db.execute('SELECT is_demo FROM Food').fetchone()[0]==1
        assert db.execute('PRAGMA foreign_key_check').fetchall()==[]

def test_invalid_patch_keeps_existing_rows(client,prepared):
    meal=client.post('/api/meal-logs',json=MEAL,headers=prepared).json['meal_log_id']
    exercise=client.post('/api/exercise-logs',json=EXERCISE,headers=prepared).json['exercise_id']
    assert client.patch(f'/api/meal-logs/{meal}',json={'amount':-1},headers=prepared).status_code==400
    assert client.patch(f'/api/exercise-logs/{exercise}',json={'distance':-1},headers=prepared).status_code==400
    assert client.patch('/api/body-composition/2',json={'user_id':2},headers=prepared).status_code==400
    assert client.get('/api/meal-logs?date=2026-10-13',headers=prepared).json['logs'][0]['amount']==200
    assert client.get('/api/exercise-logs?date=2026-10-13',headers=prepared).json['logs'][0]['distance']==3
