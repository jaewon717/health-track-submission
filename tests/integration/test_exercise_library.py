import json
from pathlib import Path
import pytest
from backend.manage import seed_catalog

@pytest.fixture
def library(app):
    source=Path(__file__).resolve().parents[2]/'database/exercise_library.json'
    seed_catalog(Path(app.config['DATABASE']),json.loads(source.read_text()))

def test_library_requires_login(client):
    assert client.get('/api/exercises/library').status_code==401

def test_library_groups_unique_and_direct_record(client,prepared,library):
    data=client.get('/api/exercises/library',headers=prepared).get_json()
    from jsonschema import Draft202012Validator
    spec=json.loads((Path(__file__).resolve().parents[2]/'docs/semester-2/05-domestic-training/openapi.json').read_text())
    Draft202012Validator(spec['paths']['/api/exercises/library']['get']['responses']['200']['content']['application/json']['schema']).validate(data)
    assert data['total']==49
    assert set(x['group'] for x in data['items'])=={'chest','shoulders','back','arms','legs','core'}
    assert len({x['exercise_key'] for x in data['items']})==data['total']
    selected=next(x for x in data['items'] if x['exercise_name']=='인클라인 벤치프레스')
    assert selected['equipment_label']=='바벨'
    result=client.post('/api/exercise-logs',headers=prepared,json={'template_id':selected['template_id'],'exercise_date':'2026-10-13','duration':10,'sets':3,'reps':10,'weight':40,'pain':False})
    assert result.status_code==201,result.json
    current=client.get('/api/exercises/library',headers=prepared).get_json()
    saved=next(x for x in current['items'] if x['exercise_key']==selected['exercise_key'])
    assert saved['last_record']['weight']==40
    assert saved['last_record']['sets']==3
    assert client.post('/api/auth/register',json={'email':'library-other@example.com','password':'Password123!','name':'다른 사용자'}).status_code==201
    token=client.post('/api/auth/login',json={'email':'library-other@example.com','password':'Password123!'}).json['access_token']
    other=client.get('/api/exercises/library',headers={'Authorization':'Bearer '+token}).json
    assert all(x['last_record'] is None for x in other['items'])
