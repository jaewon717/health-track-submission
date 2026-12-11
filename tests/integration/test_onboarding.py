import copy
import json
from pathlib import Path
import pytest
from sqlalchemy import select, func
from backend.manage import seed_catalog


def settings():
    return dict(purpose='muscle',experience='beginner',equipment='bodyweight',days=3,minutes=45,
        pain_areas=[],body=dict(height=175,weight=70,age=25,sex='male',body_fat_rate=18,muscle_mass=30),
        activity_level='moderate',target_weight=73,end_date='2026-12-31',
        food_terms=[{'name':'바나나','type':'R'},{'name':'우유','type':'A'}],meal_pattern='three_meals')


def test_initial_draft_complete_and_repeat(client,auth,app):
    assert client.get('/api/onboarding',headers=auth).json['completed'] is False
    d=settings()
    assert client.put('/api/onboarding/draft',headers=auth,json={'draft':d,'step':4}).status_code==200
    assert client.get('/api/onboarding',headers=auth).json['step']==4
    for _ in range(2):
        r=client.put('/api/onboarding',headers=auth,json=d)
        assert r.status_code==200,r.json
    s=client.get('/api/onboarding',headers=auth).json
    assert s['completed'] and s['draft'] is None
    assert s['settings']['food_terms']==d['food_terms']
    assert s['goal']['goal_type']=='bulk'
    assert client.get('/api/dashboard/summary',headers=auth).json['ready']
    with app.extensions['engine'].connect() as db:
        for name in ('BodyComposition','Goal','Activity'):
            assert db.scalar(select(func.count()).select_from(app.extensions['tables'][name]))==1


@pytest.mark.parametrize('field,value', [('days',0),('days',8),('days','3'),('minutes',5),('purpose','unknown'),('experience','elite'),('equipment','anything'),('pain_areas',['invalid']),('pain_areas',['knee','knee']),('meal_pattern','fasting'),('target_weight',-10),('end_date','2020-01-01'),('food_terms',[{'name':'','type':'A'}]),('food_terms',[{'name':'우유','type':'A'},{'name':'우유','type':'R'}])])
def test_invalid_completion_atomic(client,auth,app,field,value):
    d=settings();d[field]=value
    assert client.put('/api/onboarding',headers=auth,json=d).status_code==400
    assert client.get('/api/onboarding',headers=auth).json['completed'] is False
    with app.extensions['engine'].connect() as db:
        assert db.scalar(select(func.count()).select_from(app.extensions['tables']['Goal']))==0


def test_owner_and_auth(client,auth):
    assert client.get('/api/onboarding').status_code==401
    assert client.put('/api/onboarding',json=settings()).status_code==401
    assert client.put('/api/onboarding',headers=auth,json=settings()).status_code==200
    client.post('/api/auth/register',json={'email':'other@example.test','password':'Password123!','name':'다른 사용자'})
    token=client.post('/api/auth/login',json={'email':'other@example.test','password':'Password123!'}).json['access_token']
    other=client.get('/api/onboarding',headers={'Authorization':'Bearer '+token}).json
    assert not other['completed'] and other['settings']=={} and other['body'] is None


@pytest.mark.parametrize('days', [1,6,7])
def test_saved_routine_defaults(client,auth,app,days):
    catalog=json.loads((Path(__file__).resolve().parents[2]/'database/domestic_catalog.json').read_text())
    seed_catalog(app.config['DATABASE'],{'foods':[],'exercises':catalog['exercises']})
    d=settings();d['days']=days
    assert client.put('/api/onboarding',headers=auth,json=d).status_code==200
    r=client.get('/api/exercise-recommendations/weekly',headers=auth)
    assert r.status_code==200,r.json
    assert len(r.json['schedule'])==days
    assert r.json['equipment']=='bodyweight' and r.json['experience']=='beginner'
    lookup={x['template_id']:x for x in catalog['exercises']}
    for day in r.json['schedule']:
        assert day['duration_min']<=45
        for e in day['exercises']:
            if e['exercise_type']=='weight':assert lookup[e['template_id']]['equipment']=='bodyweight'
    if days==7:assert r.json['schedule'][-1]['split']=='recovery'


def test_discomfort_blocks_automatic_prescription(client,auth):
    d=settings();d['pain_areas']=['knee']
    assert client.put('/api/onboarding',headers=auth,json=d).status_code==200
    r=client.get('/api/exercise-recommendations/weekly',headers=auth)
    assert r.status_code==200 and not r.json['schedule'] and r.json['warnings']


def test_edit_settings_does_not_add_body_record(client,auth,app):
    d=settings();client.put('/api/onboarding',headers=auth,json=d)
    d['days']=7;d['food_terms']=[]
    assert client.put('/api/onboarding',headers=auth,json=d).status_code==200
    assert client.get('/api/onboarding',headers=auth).json['settings']['days']==7
    with app.extensions['engine'].connect() as db:
        assert db.scalar(select(func.count()).select_from(app.extensions['tables']['BodyComposition']))==1


def test_food_term_excludes_matching_foods(client,auth):
    d=settings();d['food_terms']=[{'name':'검증용','type':'A'}]
    assert client.put('/api/onboarding',headers=auth,json=d).status_code==200
    r=client.post('/api/meal-recommendations/generate',headers=auth,json={'date':'2026-10-13'})
    # The demo catalog contains only food names with this prefix.
    assert r.status_code==404,r.json
    assert '추천 가능한 음식이 없습니다' in r.json['error']


def test_draft_nan_rejected(client,auth):
    r=client.put('/api/onboarding/draft',headers=auth,data='{"draft":{"days":NaN},"step":1}',content_type='application/json')
    assert r.status_code==400


def test_legacy_restrictions_visible_and_replaceable(client,auth,app):
    fid=client.get('/api/foods/search?query=검증용',headers=auth).json['items'][0]['food_id']
    assert client.post('/api/food-preferences',headers=auth,json={'preferences':[{'food_id':fid,'pref_type':'A'}]}).status_code==200
    assert client.get('/api/onboarding',headers=auth).json['food_restrictions'][0]['type']=='A'
    assert client.put('/api/onboarding',headers=auth,json=settings()).status_code==200
    assert client.get('/api/onboarding',headers=auth).json['food_restrictions']==[]
    assert client.get('/api/users/mypage',headers=auth).json['food_restriction_terms']==settings()['food_terms']
