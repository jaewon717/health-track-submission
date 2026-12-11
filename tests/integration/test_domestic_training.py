import json,sqlite3,time
from pathlib import Path
import pytest
from backend.manage import seed_catalog
ROOT=Path(__file__).resolve().parents[2]

@pytest.fixture
def domestic(app):
    data=json.loads((ROOT/'database/domestic_catalog.json').read_text())
    chosen=[f for f in data['foods'] if '햇반' in f['food_name']][:3]+[f for f in data['foods'] if f['food_name']=='비빔밥'][:2]
    seed_catalog(app.config['DATABASE'],{'foods':chosen,'exercises':data['exercises']})
    return chosen

def test_search_brand_domestic_and_logging(client,prepared,domestic):
    r=client.get('/api/foods/search',query_string={'query':'햇반','market':'KR'},headers=prepared)
    assert r.status_code==200 and r.json['total']>0
    f=r.json['items'][0];assert f['market']=='KR' and f['source_id'].startswith('KR:')
    if f['brand']:
        r=client.get('/api/foods/search',query_string={'query':f['brand'][:20]},headers=prepared)
        assert r.json['total']>0
    m=client.post('/api/meal-logs',json={'food_id':f['food_id'],'amount':210,'meal_type':'lunch','meal_date':'2026-10-13'},headers=prepared)
    assert m.status_code==201 and m.json['calories']==round(f['calories_per_100g']*2.1,2)
    assert client.get('/api/foods/search?query=a&market=bad',headers=prepared).status_code==400

def test_evidence_route_is_scoped(client,prepared,domestic):
    for day in ['2026-10-10','2026-10-13']:
        r=client.post('/api/exercise-logs',headers=prepared,json={'template_id':5000,'exercise_date':day,'duration':15,'sets':3,'reps':13,'weight':40,'rir':2})
        assert r.status_code==201
    plan=client.get('/api/exercise-recommendations/weekly?days=2&session_minutes=120',headers=prepared)
    assert plan.status_code==200 and plan.json['policy']=='healthtrack_evidence_routine_v2'
    moves=[e for d in plan.json['schedule'] for e in d['exercises'] if e.get('exercise_key')=='bench_press']
    assert moves and moves[0]['progression']['action']=='increase_load'
    client.post('/api/auth/register',json={'email':'other@example.test','password':'Password123','name':'다른 사용자'})
    h={'Authorization':'Bearer '+client.post('/api/auth/login',json={'email':'other@example.test','password':'Password123'}).json['access_token']}
    client.post('/api/goals',json={'goal_type':'diet','target_weight':70,'start_date':'2026-10-13'},headers=h)
    other=client.get('/api/exercise-recommendations/weekly',headers=h).json
    assert all(e['progression']['recommended_weight_kg'] is None for d in other['schedule'] for e in d['exercises'] if e['exercise_type']=='weight')

@pytest.mark.parametrize('body',[{'rir':-1},{'rir':11},{'pain':'yes'}])
def test_effort_validation(client,prepared,body):
    r=client.post('/api/exercise-logs',headers=prepared,json={'template_id':2,'exercise_date':'2026-10-13','duration':20,'sets':3,'reps':10,**body})
    assert r.status_code==400

def test_reset_one_time_revokes_token(client,auth,app):
    sent=[];app.config['PASSWORD_RESET_SENDER']=lambda email,token:sent.append((email,token))
    assert client.post('/api/auth/password-reset/request',json={'email':'test@example.com'}).status_code==202
    token=sent[0][1]
    with sqlite3.connect(app.config['DATABASE']) as c:assert c.execute('SELECT token_hash FROM PasswordReset').fetchone()[0]!=token
    data={'token':token,'new_password':'NewPassword123'}
    assert client.post('/api/auth/password-reset/confirm',json=data).status_code==200
    assert client.get('/api/users/profile',headers=auth).status_code==401
    assert client.post('/api/auth/password-reset/confirm',json=data).status_code==400
    assert client.post('/api/auth/login',json={'email':'test@example.com','password':'NewPassword123'}).status_code==200

def test_reset_missing_mail_expired_unknown(client,auth,app,monkeypatch):
    for k in ['SMTP_HOST','SMTP_FROM','PASSWORD_RESET_URL']:monkeypatch.delenv(k,raising=False)
    assert client.post('/api/auth/password-reset/request',json={'email':'test@example.com'}).status_code==503
    sent=[];app.config['PASSWORD_RESET_SENDER']=lambda email,token:sent.append(token)
    known=client.post('/api/auth/password-reset/request',json={'email':'test@example.com'})
    unknown=client.post('/api/auth/password-reset/request',json={'email':'none@example.com'})
    assert known.json==unknown.json and known.status_code==unknown.status_code==202 and len(sent)==1
    with sqlite3.connect(app.config['DATABASE']) as c:c.execute('UPDATE PasswordReset SET expires_at=?',(int(time.time())-1,))
    assert client.post('/api/auth/password-reset/confirm',json={'token':sent[0],'new_password':'NewPassword123'}).status_code==400

def test_demo_and_remember(client,auth):
    assert client.get('/api/demo/summary').json['read_only'] is True
    r=client.post('/api/auth/login',json={'email':'test@example.com','password':'Password123!','remember_me':True})
    assert r.json['expires_in']==604800
    assert client.post('/api/auth/login',json={'email':'test@example.com','password':'Password123!','remember_me':'true'}).status_code==400

def test_auth_rate_limit(client):
    for i in range(20):assert client.post('/api/auth/login',json={'email':'x@example.test','password':'bad'}).status_code==401
    assert client.post('/api/auth/login',json={'email':'x@example.test','password':'bad'}).status_code==429

def test_us_filter_and_korean_multiword(client,prepared,domestic,app):
    from sqlalchemy import insert
    with app.extensions['sessions'].begin() as s:
        s.execute(insert(app.extensions['tables']['Food']).values(food_id=9999,food_name='Rice US',source_id='FDC:9999',is_active=True,is_demo=False))
    data=client.get('/api/foods/search?query=Rice&market=US',headers=prepared).json
    assert data['total']==1 and data['items'][0]['food_id']==9999
    name=domestic[0]['food_name']
    query='햇반 '+name.replace('햇반','')[:2]
    assert client.get('/api/foods/search',query_string={'query':query,'market':'KR'},headers=prepared).json['total']>0

def test_same_day_counts_one_and_volume_completion(client,prepared):
    for _ in range(2):
        assert client.post('/api/exercise-logs',headers=prepared,json={'template_id':2,'duration':15,'sets':2,'planned_sets':4,'reps':10,'weight':40,'exercise_date':'2026-10-13'}).status_code==201
    report=client.get('/api/reports/weekly',headers=prepared).json['exercise']
    assert report['count']==1 and report['record_count']==2 and report['total_volume_kg']==1600
    record=client.get('/api/exercise-logs?date=2026-10-13',headers=prepared).json['logs'][0]
    assert record['completion_percent']==50
    r=client.patch('/api/exercise-logs/'+str(record['exercise_id']),headers=prepared,json={'sets':5})
    assert r.status_code==400

def test_password_change_invalidates_reset_request(client,auth,app):
    sent=[];app.config['PASSWORD_RESET_SENDER']=lambda e,t:sent.append(t)
    client.post('/api/auth/password-reset/request',json={'email':'test@example.com'})
    client.patch('/api/users/password',headers=auth,json={'current_password':'Password123!','new_password':'ChangedPassword123'})
    assert client.post('/api/auth/password-reset/confirm',json={'token':sent[0],'new_password':'NewPassword123'}).status_code==400
