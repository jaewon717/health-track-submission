import json
import re
import sqlite3
from pathlib import Path
import pytest
from backend.db import initialize
from scripts.scenario import scenario

ROOT=Path(__file__).resolve().parents[2]

def test_all_designed_routes_registered(app):
    html=(ROOT/'docs/api/HealthTrack_API.html').read_text()
    designed=set(re.findall(r'method:"(GET|POST)",endpoint:"([^"]+)"',html))
    registered={(method,rule.rule) for rule in app.url_map.iter_rules() if rule.rule.startswith('/api/') for method in rule.methods if method not in ('OPTIONS','HEAD')}
    assert len(designed)==20
    assert designed <= registered
    assert ('GET', '/api/exercises/library') in registered
    assert len(registered)==42


def test_original_response_keys_and_full_scenario(client):
    html=(ROOT/'docs/api/HealthTrack_API.html').read_text()
    specs={}
    for block in re.split(r'\{id:',html)[1:21]:
        api_id=int(block.split(',')[0])
        example=re.search(r"res:'(.*?)',\s*(?:formula|logic):",block,re.S).group(1)
        specs[api_id]=json.loads(re.sub(r'<[^>]+>','',example.replace('\\n','\n')))
    def has_keys(actual,expected):
        if isinstance(expected,dict):
            assert isinstance(actual,dict)
            for key,value in expected.items():
                assert key in actual,key
                has_keys(actual[key],value)
        elif isinstance(expected,list):
            assert isinstance(actual,list)
            if actual and expected: has_keys(actual[0],expected[0])
    token=None
    visited=set()
    for api_id,name,method,path,body,status in scenario():
        result=client.open(path,method=method,json=body,headers={'Authorization':'Bearer '+token} if token else {})
        assert result.status_code==status,(name,result.get_json())
        content=result.get_json()
        has_keys(content,specs[api_id])
        if api_id==2: token=content['access_token']
        visited.add(api_id)
    assert visited==set(range(1,21))


def test_historical_progress_does_not_use_future_goal(client,prepared):
    client.post('/api/body-composition',json={'height':175,'weight':74.5,'body_fat_rate':19.5,'muscle_mass':32.2,'age':24,'sex':'male','measured_date':'2026-10-10'},headers=prepared)
    client.post('/api/goals',json={'goal_type':'diet','target_weight':65,'start_date':'2026-10-13','end_date':'2026-12-31'},headers=prepared)
    result=client.get('/api/progress?period=custom&start_date=2026-10-07&end_date=2026-10-12',headers=prepared)
    assert result.status_code==200
    assert result.get_json()['goal_achievement_rate'] is None


def test_existing_erd_database_preserved(tmp_path):
    path=tmp_path/'legacy.sqlite3'
    with sqlite3.connect(path) as db:
        db.executescript((ROOT/'database/healthtrack_schema.sql').read_text())
        db.execute('INSERT INTO "User" (user_id,email,name) VALUES (7,?,?)',('legacy@example.com','기존 사용자'))
        db.execute('INSERT INTO Food (food_id,category,calories_per_100g) VALUES (99,?,?)',('기존 음식',100))
    initialize(path)
    with sqlite3.connect(path) as db:
        assert db.execute('SELECT user_id,email,name FROM "User"').fetchone()==(7,'legacy@example.com','기존 사용자')
        assert db.execute('SELECT food_id,category,calories_per_100g,food_name FROM Food').fetchone()==(99,'기존 음식',100,None)
        assert db.execute('PRAGMA foreign_key_check').fetchall()==[]


def test_missing_configuration_and_no_database(tmp_path):
    from backend.app import create_app
    with pytest.raises(RuntimeError): create_app({'SECRET_KEY':'short','DATABASE':str(tmp_path/'none')})
    with pytest.raises(RuntimeError): create_app({'SECRET_KEY':'x'*40,'DATABASE':str(tmp_path/'none')})
