import json
from pathlib import Path
import pytest
from jsonschema import Draft202012Validator
from scripts.scenario import scenario

ROOT=Path(__file__).resolve().parents[2]
DOC=ROOT/'docs/semester-2/04-backend-completion'

def test_openapi_examples_match_schemas():
    specification=json.loads((DOC/'openapi.json').read_text())
    evidence=json.loads((DOC/'evidence/http-results.json').read_text())
    operations={(method.upper(),path):op for path,methods in specification['paths'].items() for method,op in methods.items()}
    assert len(operations)==34
    for record in evidence['requests']:
        if not record['path'].startswith('/api/') or record['status']>=400: continue
        path=__import__('re').sub(r'/\d+$','/{id}',record['path'].split('?')[0])
        op=operations[(record['method'],path)]
        if record['status']==204: continue
        schema=op['responses'][str(record['status'])]['content']['application/json']['schema']
        Draft202012Validator.check_schema(schema)
        Draft202012Validator(schema).validate(record['response'])
    for api_id,_,method,path,body,_ in scenario():
        if body is not None:
            request_schema=operations[(method,path.split('?')[0])]['requestBody']['content']['application/json']['schema']
            Draft202012Validator.check_schema(request_schema)
            Draft202012Validator(request_schema).validate(body)

def test_postman_has_twenty_api_operations_and_blank_tokens():
    collection=json.loads((DOC/'HealthTrack.postman_collection.json').read_text())
    environment=json.loads((DOC/'HealthTrack.postman_environment.json').read_text())
    assert len(collection['item'])==40
    assert len({(i['request']['method'],i['request']['url'].split('?')[0]) for i in collection['item']})==34
    assert collection['item'][-2]['request']['url'].endswith('/api/auth/logout')
    assert all(not v['value'] for v in environment['values'] if v['key'] in ('password','access_token'))

def test_actual_responses_fit_openapi(client):
    spec=json.loads((DOC/'openapi.json').read_text())
    token=None
    for api_id,_,method,path,body,status in scenario():
        response=client.open(path,method=method,json=body,headers={'Authorization':'Bearer '+token} if token else {})
        assert response.status_code==status
        content=response.get_json()
        schema=spec['paths'][path.split('?')[0]][method.lower()]['responses'][str(status)]['content']['application/json']['schema']
        Draft202012Validator(schema).validate(content)
        if api_id==2: token=content['access_token']
