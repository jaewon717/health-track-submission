import json,re
from pathlib import Path
from jsonschema import Draft202012Validator
ROOT=Path(__file__).resolve().parents[2]
DOC=ROOT/'docs/semester-2/05-domestic-training'

def test_v3_evidence_and_live_routes(app):
    spec=json.loads((DOC/'openapi.json').read_text())
    trace=json.loads((DOC/'evidence/http-results.json').read_text())
    actual={(m,re.sub(r'<int:[^>]+>','{id}',r.rule)) for r in app.url_map.iter_rules() if r.rule.startswith('/api/') for m in r.methods-{'OPTIONS','HEAD'}}
    described={(m.upper(),p) for p,methods in spec['paths'].items() for m in methods}
    assert actual==described
    for row in trace['requests']:
        if not row['path'].startswith('/api/') or row['status']>=400 or row['status']==204:continue
        path=re.sub(r'/\d+$','/{id}',row['path'].split('?')[0])
        op=spec['paths'][path][row['method'].lower()]
        schema=op['responses'][str(row['status'])]['content']['application/json']['schema']
        Draft202012Validator.check_schema(schema)
        Draft202012Validator(schema).validate(row['response'])
    assert 'remember_me' in spec['paths']['/api/auth/login']['post']['requestBody']['content']['application/json']['schema']['properties']
    assert 'rir' in spec['paths']['/api/exercise-logs']['post']['requestBody']['content']['application/json']['schema']['properties']

def test_v3_no_reset_token_in_evidence():
    trace=json.loads((DOC/'evidence/http-results.json').read_text())
    for row in trace['requests']:
        if isinstance(row['request_body'],dict):
            for key in ['password','current_password','new_password','token']:
                if key in row['request_body']:assert row['request_body'][key]=='[REDACTED]'
    env=json.loads((DOC/'HealthTrack.postman_environment.json').read_text())
    assert all(not v['value'] for v in env['values'] if 'password' in v['key'] or 'token' in v['key'])
