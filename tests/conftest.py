import json
from datetime import date
from pathlib import Path
import pytest
from backend.app import create_app
from backend.db import initialize
from backend.manage import seed_catalog

ROOT = Path(__file__).resolve().parents[1]
from scripts.prepare_catalogs import prepare
prepare()
@pytest.fixture
def app(tmp_path):
    # 테스트마다 독립적인 임시 DB를 만들고 종료 시 엔진을 해제합니다.
    path = tmp_path / 'test.sqlite3'
    initialize(path)
    seed_catalog(path, json.loads((ROOT / 'database/demo_catalog.json').read_text()))
    application = create_app({'TESTING':True,'DATABASE':str(path),'SECRET_KEY':'test-only-secret-key-not-for-production-123456','BCRYPT_ROUNDS':4,'TODAY':lambda:date(2026,10,13),'PASSWORD_RESET_DEMO_MODE':False})
    yield application
    application.extensions['engine'].dispose()
@pytest.fixture
def client(app):
    return app.test_client()
@pytest.fixture
def auth(client):
    data={'email':'test@example.com','password':'Password123!','name':'테스트'}
    assert client.post('/api/auth/register',json=data).status_code==201
    return {'Authorization':'Bearer '+client.post('/api/auth/login',json=data).get_json()['access_token']}
@pytest.fixture
def prepared(client,auth):
    requests=[('/api/goals',{'goal_type':'diet','target_weight':68,'start_date':'2026-10-01','end_date':'2026-12-31','weekly_exercise_target':4}),('/api/body-composition',{'height':175,'weight':75,'body_fat_rate':20,'muscle_mass':32,'age':24,'sex':'male','measured_date':'2026-10-07'}),('/api/body-composition',{'height':175,'weight':74,'body_fat_rate':19,'muscle_mass':32.5,'age':24,'sex':'male','measured_date':'2026-10-13'})]
    requests.append(('/api/activity',{'activity_level':'moderate'}))
    for path,data in requests:
        result=client.post(path,json=data,headers=auth)
        assert result.status_code==201,result.get_json()
    return auth
