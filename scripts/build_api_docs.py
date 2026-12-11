import json
import re
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit
from scenario import scenario

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'docs/semester-2/03-backend'
HTTP=json.loads((OUT/'evidence/http-results.json').read_text())
records={r['api_id']:r for r in HTTP['requests'] if r['api_id']}
html=(ROOT/'docs/api/HealthTrack_API.html').read_text()
names={int(i):name for i,name in re.findall(r'\{id:(\d+),name:"([^"]+)"',html)}


def schema(value,key=''):
    if isinstance(value,dict):
        props={k:schema(v,k) for k,v in value.items()}
        result={'type':'object','properties':props,'required':list(props)}
        if key in ('body_composition','goal'): result={'anyOf':[result,{'type':'null'}]}
        return result
    if isinstance(value,list): return {'type':'array','items':schema(value[0]) if value else {}}
    if value is None:
        if key in ('last_meal_date','last_exercise_date','date'): return {'type':['string','null'],'format':'date'}
        return {'type':['number','null']}
    if isinstance(value,bool): return {'type':'boolean'}
    if isinstance(value,(float,int)):
        return {'type':['number','null']} if key in ('weight_change','fat_change','muscle_mass','body_fat_rate','weight_change_7days','goal_achievement_rate','weekly_exercise_target','sets','reps','weight','exercise') else {'type':'number'}
    result={'type':'string'}
    if re.fullmatch(r'\d{4}-\d{2}-\d{2}',value): result['format']='date'
    return result


def request_schema(body,api_id):
    result=schema(body)
    result['required']=[k for k in body if k not in ('weekly_exercise_target','sets','reps','weight') or api_id==7]
    if api_id in (1,2):
        result['properties']['password'].update(minLength=8 if api_id==1 else 1,writeOnly=True,description='회원가입: 영문·숫자를 포함한 8자 이상. UTF-8 기준 최대 72바이트입니다.')
        result['properties']['email'].update(format='email',maxLength=100)
    rules={'goal_type':{'type':'string','enum':['diet','bulk','maintain','lean_mass']},'activity_level':{'type':'string','enum':['sedentary','light','moderate','active','very_active']},'meal_type':{'type':'string','enum':['breakfast','lunch','dinner','snack']},'height':{'type':'number','minimum':50,'maximum':300},'body_fat_rate':{'type':'number','minimum':0,'maximum':80},'bmr':{'type':'number','minimum':500,'maximum':10000},'target_weight':{'type':'number','minimum':20,'maximum':500},'duration':{'type':'number','minimum':.1,'maximum':1440},'amount':{'type':'number','minimum':.1,'maximum':10000},'weekly_exercise_target':{'type':'integer','minimum':1,'maximum':100},'food_id':{'type':'integer','minimum':1,'maximum':100000},'template_id':{'type':'integer','minimum':1,'maximum':100000},'sets':{'type':'integer','minimum':1,'maximum':1000},'reps':{'type':'integer','minimum':1,'maximum':10000}}
    for key in body:
        if key in rules: result['properties'][key]=rules[key]
    if api_id==7:
        result['properties']['weight']={'type':'number','minimum':20,'maximum':500}
        result['properties']['muscle_mass']={'type':'number','minimum':0,'description':'입력한 체중 이하입니다.'}
    if api_id==16:
        result['properties']['weight']={'type':'number','minimum':0,'maximum':1000,'description':'운동 기구 중량입니다. 소모 칼로리 계산에는 체성분의 체중을 사용합니다.'}
    if api_id==11:
        result['properties']['preferences']={'type':'array','minItems':1,'maxItems':100,'items':{'type':'object','required':['food_id','pref_type'],'properties':{'food_id':rules['food_id'],'pref_type':{'type':'string','enum':['P','R','A']}}}}
    return result

spec={'openapi':'3.1.0','info':{'title':'HealthTrack Backend API','version':'1.0.0','description':'1학기 API 20개에 대한 실행 계약입니다. 테스트 예제는 검증용 카탈로그를 사용합니다. 상세 계산 기준과 설계 차이는 03-core-logic.md 및 05-design-decisions.md를 참조합니다.'},'servers':[{'url':'http://127.0.0.1:5000'}],'security':[{'bearerAuth':[]}],'paths':{},'components':{'securitySchemes':{'bearerAuth':{'type':'http','scheme':'bearer','bearerFormat':'JWT'}},'schemas':{'Error':{'type':'object','required':['error'],'properties':{'error':{'type':'string'}}}}}}
for api_id,record in sorted(records.items()):
    path=record['path'].split('?')[0]
    operation={'operationId':f'api{api_id:02d}','summary':names[api_id],'tags':[path.split('/')[2]],'responses':{str(record['status']):{'description':'정상 처리','content':{'application/json':{'schema':schema(record['response']),'example':record['response']}}}}}
    if api_id in (1,2): operation['security']=[]
    for status,description in [(400,'입력값 오류'),(401,'인증 실패'),(404,'사용자 또는 필요한 데이터 없음'),(409,'중복 또는 불완전한 기준 데이터'),(413,'요청 본문 크기 초과'),(415,'JSON Content-Type 필요'),(500,'DB 처리 오류')]:
        operation['responses'][str(status)]={'description':description,'content':{'application/json':{'schema':{'$ref':'#/components/schemas/Error'}}}}
    body=next(s[4] for s in scenario() if s[0]==api_id)
    if body is not None:
        operation['requestBody']={'required':True,'content':{'application/json':{'schema':request_schema(body,api_id),'example':body}}}
    query={8:[('limit',False,{'type':'integer','minimum':1,'maximum':100,'default':6})],14:[('date',True,{'type':'string','format':'date'})],17:[('date',False,{'type':'string','format':'date'}),('start_date',False,{'type':'string','format':'date'}),('end_date',False,{'type':'string','format':'date'})],18:[('period',False,{'type':'string','enum':['weekly','monthly','custom'],'default':'weekly'}),('start_date',False,{'type':'string','format':'date'}),('end_date',False,{'type':'string','format':'date'})]}.get(api_id,[])
    if query: operation['parameters']=[{'in':'query','name':name,'required':required,'schema':s} for name,required,s in query]
    if api_id==17: operation['description']='date 또는 start_date와 end_date를 지정합니다. 둘을 함께 지정할 수 없으며 조회 범위는 최대 367일입니다.'
    if api_id==18: operation['description']='weekly: 최근 7일, monthly: 최근 30일입니다. custom은 start_date와 end_date가 필요합니다. 동일 기간 분석 결과는 갱신합니다.'
    spec['paths'].setdefault(path,{})[record['method'].lower()]=operation
(OUT/'openapi.json').write_text(json.dumps(spec,ensure_ascii=False,indent=2))

items=[]
replacements={'2026-10-13':'{{today}}','2026-10-07':'{{week_start}}','2026-10-01':'{{goal_start}}','2026-12-12':'{{goal_end}}','demo@example.com':'{{email}}','ExampleOnly123!':'{{password}}'}
for api_id,name,method,path,body,status in scenario():
    url='{{base_url}}'+path
    for old,new in replacements.items(): url=url.replace(old,new)
    request={'method':method,'header':[],'url':url,'description':names[api_id],'auth':{'type':'noauth'} if api_id in (1,2) else {'type':'bearer','bearer':[{'key':'token','value':'{{access_token}}','type':'string'}]}}
    if body:
        raw=json.dumps(body,ensure_ascii=False,indent=2)
        for old,new in replacements.items(): raw=raw.replace(old,new)
        request['body']={'mode':'raw','raw':raw,'options':{'raw':{'language':'json'}}}
        request['header']=[{'key':'Content-Type','value':'application/json'}]
    tests=[f"pm.test('HTTP {status}', () => pm.response.to.have.status({status}));"]
    if api_id==2: tests.append("if (pm.response.code === 200) pm.environment.set('access_token', pm.response.json().access_token);")
    item={'name':f'{api_id:02d} {name}','request':request,'event':[{'listen':'test','script':{'type':'text/javascript','exec':tests}}]}
    if api_id==1:
        item['event'].append({'listen':'prerequest','script':{'type':'text/javascript','exec':["const seoul = new Intl.DateTimeFormat('en-CA', {timeZone: 'Asia/Seoul', year:'numeric', month:'2-digit', day:'2-digit'}).format(new Date());", "const day = new Date(seoul + 'T00:00:00Z');", "for (const [key, offset] of Object.entries({today:0, week_start:-6, goal_start:-12, goal_end:60})) { const d = new Date(day); d.setUTCDate(d.getUTCDate()+offset); pm.environment.set(key, d.toISOString().slice(0,10)); }", "pm.environment.set('email', 'healthtrack-' + Date.now() + '@example.com');", "if (!pm.environment.get('password')) pm.environment.set('password', 'ExampleOnly123!');"]}})
    items.append(item)
collection={'info':{'name':'HealthTrack - Backend 20 APIs','schema':'https://schema.getpostman.com/json/collection/v2.1.0/collection.json','description':'검증용 카탈로그가 등록된 로컬 DB에서 순서대로 실행합니다. 회원가입 전 스크립트가 예제 계정과 날짜를 설정합니다. 마지막 요청은 로그아웃입니다.'},'item':items}
(OUT/'HealthTrack.postman_collection.json').write_text(json.dumps(collection,ensure_ascii=False,indent=2))
(OUT/'HealthTrack.postman_environment.json').write_text(json.dumps({'name':'HealthTrack Local','values':[{'key':key,'value':value,'enabled':True,'type':'secret' if key in ('password','access_token') else 'default'} for key,value in [('base_url','http://127.0.0.1:5000'),('email',''),('password',''),('access_token',''),('today',''),('week_start',''),('goal_start',''),('goal_end','')]],'_postman_variable_scope':'environment'},ensure_ascii=False,indent=2))
print('OpenAPI: 20 operations; Postman: 21 ordered requests')
