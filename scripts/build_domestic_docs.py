import json
import re
from pathlib import Path
from urllib.parse import parse_qsl,urlsplit,unquote
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'docs/semester-2/05-domestic-training'
trace=json.loads((OUT/'evidence/http-results.json').read_text())

def canonical(path):return re.sub(r'/\d+$','/{id}',path.split('?')[0])
def shape(v,key=''):
    if isinstance(v,dict):
        if key in ('volume_kg_by_target','duration_min_by_type','duration_min_by_date','weekly_sets_by_target'):
            return {'type':'object','additionalProperties':{'type':'number'}}
        result={'type':'object','properties':{k:shape(x,k) for k,x in v.items()},'required':list(v)}
        if key in ('goal','body_composition'):return {'anyOf':[result,{'type':'null'}]}
        return result
    if isinstance(v,list):
        variants={json.dumps(shape(x),sort_keys=True):shape(x) for x in v}
        return {'type':'array','items':{'anyOf':list(variants.values())} if variants else {}}
    if isinstance(v,bool):return {'type':'boolean'}
    if v is None:
        return {'type':['string','null']} if key in ('date','last_exercise_date','last_meal_date','brand','market','source_date','exercise_key','equipment','movement_pattern','target_muscle','heart_rate_intensity') else {'type':['number','null']}
    if isinstance(v,(int,float)):
        nullable=key in ('serving_g','planned_sets','rir','volume_kg','completion_percent','estimated_max_hr_percent','average_speed_kmh','recommended_weight_kg','sets','reps','weight','age','body_fat_rate','muscle_mass','distance','heart_rate','body_weight_kg','goal_achievement_rate','weekly_exercise_target','weight_change','fat_change','weight_change_7days','exercise')
        return {'type':['number','null']} if nullable else {'type':'number'}
    if key in ('source_id','source_url','original_name','sex','brand','market','source_date','exercise_key','equipment','movement_pattern','target_muscle','heart_rate_intensity'):return {'type':['string','null']}
    if key=='date':return {'type':['string','null']}
    return {'type':'string'}

def num(lo,hi,integer=False,nullable=False):return {'type':['integer' if integer else 'number','null'] if nullable else ('integer' if integer else 'number'),'minimum':lo,'maximum':hi}
def enum(values):return {'type':'string','enum':values.split()}
DATE={'type':'string','format':'date'}
BODY={'height':num(50,300),'weight':num(20,500),'body_fat_rate':num(0,100),'muscle_mass':num(0,500),'age':num(18,100,True),'sex':enum('male female'),'measured_date':DATE}
MEAL={'food_id':num(1,2147483647,True),'amount':num(.1,10000),'meal_type':enum('breakfast lunch dinner snack'),'meal_date':DATE,'is_cheat_day':{'type':'boolean','default':False}}
EX={'rir':num(0,10,True,True),'pain':{'type':'boolean','default':False},'planned_sets':num(1,1000,True,True),'template_id':num(1,2147483647,True),'duration':num(.1,1440),'sets':num(1,1000,True,True),'reps':num(1,10000,True,True),'weight':num(0,1000,nullable=True),'distance':num(0,1000,nullable=True),'heart_rate':num(30,250,True,True),'exercise_date':DATE}
PASSWORD={'type':'string','writeOnly':True,'description':'영문·숫자 포함 8자 이상, UTF-8 최대 72바이트. 현재 비밀번호는 기존 값으로 검증합니다.'}
EMAIL={'type':'string','format':'email','maxLength':100}
NAME={'type':'string','minLength':1,'maxLength':50}

def request_schema(path,method,example):
    fields={};required=[]
    if path.startswith('/api/body-composition'):fields=BODY;required=list(BODY)
    elif path.startswith('/api/meal-logs'):fields=MEAL;required=[k for k in MEAL if k!='is_cheat_day']
    elif path.startswith('/api/exercise-logs'):fields=EX;required=['template_id','duration','exercise_date']
    elif path=='/api/activity':fields={'activity_level':enum('sedentary light moderate active very_active')};required=list(fields)
    elif path=='/api/goals':
        fields={'goal_type':enum('diet bulk maintain lean_mass'),'target_weight':num(20,500),'start_date':DATE,'end_date':DATE,'weekly_exercise_target':num(1,100,True)};required=[k for k in fields if k!='weekly_exercise_target']
    elif path=='/api/auth/register':fields={'email':EMAIL,'password':PASSWORD,'name':NAME};required=list(fields)
    elif path=='/api/auth/login':fields={'email':EMAIL,'password':PASSWORD,'remember_me':{'type':'boolean','default':False}};required=['email','password']
    elif path=='/api/auth/password-reset/request':fields={'email':EMAIL};required=['email']
    elif path=='/api/auth/password-reset/confirm':fields={'token':{'type':'string','minLength':20,'maxLength':256,'writeOnly':True},'new_password':PASSWORD};required=list(fields)
    elif path=='/api/users/password':fields={'current_password':PASSWORD,'new_password':PASSWORD};required=list(fields)
    elif path=='/api/users/profile':fields={'email':EMAIL,'name':NAME,'current_password':PASSWORD}
    elif path=='/api/food-preferences':
        fields={'preferences':{'type':'array','minItems':1,'maxItems':100,'items':{'type':'object','properties':{'food_id':num(1,2147483647,True),'pref_type':enum('P R A')},'required':['food_id','pref_type']}}};required=['preferences']
    elif path=='/api/meal-recommendations/generate':fields={'date':DATE};required=['date']
    result={'type':'object','properties':fields,'required':[] if method=='PATCH' and path!='/api/users/password' else required}
    if method=='PATCH':result.update(minProperties=1,additionalProperties=False)
    if path=='/api/activity':result['additionalProperties']=False
    return result

operations={}
for row in trace['requests']:
    if row['path'].startswith('/api/') and row['status']<400:
        key=(row['method'],canonical(row['path']))
        # Prefer populated responses over cold-start variants.
        if key not in operations or not isinstance(row['response'],dict) or row['response'].get('ready') is not False:operations[key]=row
spec={'openapi':'3.1.0','info':{'title':'HealthTrack Backend','version':'3.0.0','description':'자동 BMR, 마스터 검색, CRUD, 회원 관리, 치트데이, 주간 루틴·리포트 포함. 로그 날짜는 오늘~3650일 전, 목표 기간·루틴 시작일은 별도 정책을 사용합니다.'},'servers':[{'url':'http://127.0.0.1:5000'}],'security':[{'bearerAuth':[]}],'paths':{},'components':{'securitySchemes':{'bearerAuth':{'type':'http','scheme':'bearer','bearerFormat':'JWT'}},'schemas':{'Error':{'type':'object','required':['error'],'properties':{'error':{'type':'string'}}}}}}
for (method,path),row in operations.items():
    op={'operationId':method.lower()+'_'+path.strip('/').replace('/','_').replace('-','_').replace('{id}','id'),'summary':row['name'],'responses':{str(row['status']):{'description':'처리 성공'}}}
    if path in ('/api/auth/register','/api/auth/login','/api/auth/password-reset/request','/api/auth/password-reset/confirm','/api/demo/summary'):op['security']=[]
    if row['response'] is not None:
        schema=shape(row['response'])
        if isinstance(row['response'],dict) and 'ready' in row['response']:
            schema={'anyOf':[schema,{'type':'object','required':['ready','missing_fields'],'properties':{'ready':{'const':False},'missing_fields':{'type':'array','items':{'type':'string'}}}}]}
        op['responses'][str(row['status'])]['content']={'application/json':{'schema':schema,'example':row['response']}}
    for code,desc in [('400','입력 오류'),('401','인증 실패 또는 토큰 폐기'),('404','기록·참조 데이터 없음'),('409','충돌·필수 데이터 미설정'),('413','64KiB 초과'),('415','JSON 형식 필요'),('500','DB 처리 오류')]:
        op['responses'][code]={'description':desc,'content':{'application/json':{'schema':{'$ref':'#/components/schemas/Error'}}}}
    if row['request_body'] is not None:
        op['requestBody']={'required':True,'content':{'application/json':{'schema':request_schema(path,method,row['request_body']),'example':row['request_body']}}}
    params=[]
    if '{id}' in path:params.append({'name':'id','in':'path','required':True,'schema':{'type':'integer','minimum':1}})
    queries={
        '/api/foods/search':[('market',False,enum('all KR US')),('query',True,{'type':'string','minLength':1,'maxLength':100}),('limit',False,num(1,100,True)),('page',False,num(1,100000,True))],
        '/api/exercises/search':[('query',True,{'type':'string','minLength':1,'maxLength':100}),('limit',False,num(1,100,True)),('page',False,num(1,100000,True))],
        '/api/body-composition':[('limit',False,num(1,100,True))],
        '/api/meal-logs':[('date',True,DATE)],
        '/api/exercise-logs':[('date',False,DATE),('start_date',False,DATE),('end_date',False,DATE)],
        '/api/progress':[('period',False,enum('weekly monthly custom')),('start_date',False,DATE),('end_date',False,DATE)],
        '/api/nutrition/cheat-day':[('date',False,DATE)],
        '/api/exercise-recommendations/weekly':[('experience',False,enum('beginner intermediate')),('equipment',False,enum('gym home')),('start_date',False,DATE),('days',False,num(2,5,True)),('session_minutes',False,num(20,120,True))],
        '/api/reports/weekly':[('end_date',False,DATE)]}
    if method=='GET':params += [{'name':name,'in':'query','required':required,'schema':schema} for name,required,schema in queries.get(path,[])]
    if params:op['parameters']=params
    spec['paths'].setdefault(path,{})[method.lower()]=op
(OUT/'openapi.json').write_text(json.dumps(spec,ensure_ascii=False,indent=2))

# The collection replays the real HTTP scenario; successful resource IDs are captured dynamically.
items=[]
for row in trace['requests']:
    if row['path']=='/health':continue
    path=row['path'];body=row['request_body'];name=row['name']
    url='{{base_url}}'+unquote(path)
    for route,var in [('meal-logs','meal_log_id'),('exercise-logs','exercise_id'),('body-composition','body_id'),('food-preferences','food_id')]:
        url=re.sub(r'(/api/'+route+r')/\d+',r'\1/{{'+var+'}}',url)
    for old,var in [('2026-10-13','today'),('2026-10-07','week_start'),('2026-10-01','goal_start'),('2026-12-31','goal_end')]:url=url.replace(old,'{{'+var+'}}')
    req={'method':row['method'],'url':url,'header':[],'auth':{'type':'noauth'} if path in ('/api/auth/register','/api/auth/login','/api/auth/password-reset/request','/api/auth/password-reset/confirm','/api/demo/summary') else {'type':'bearer','bearer':[{'key':'token','value':'{{access_token}}','type':'string'}]}}
    if body is not None:
        body=dict(body)
        if 'email' in body:body['email']='{{email}}'
        for key in ('password','current_password','new_password'):
            if key in body:body[key]='{{new_password}}' if key=='new_password' or name=='새 비밀번호 로그인' else '{{password}}'
        if 'token' in body:body['token']='{{reset_token}}'
        if name=='재설정 후 로그인':body['password']='{{reset_password}}'
        if name=='비밀번호 재설정 확인':body['new_password']='{{reset_password}}'
        raw=json.dumps(body,ensure_ascii=False,indent=2)
        for key,var in [('food_id','food_id'),('template_id','template_id')]:raw=re.sub(r'("'+key+r'": )\d+',r'\1{{'+var+'}}',raw)
        for old,var in [('2026-10-13','today'),('2026-10-07','week_start'),('2026-10-01','goal_start'),('2026-12-31','goal_end')]:raw=raw.replace(old,'{{'+var+'}}')
        req.update(header=[{'key':'Content-Type','value':'application/json'}],body={'mode':'raw','raw':raw,'options':{'raw':{'language':'json'}}})
    tests=[f"pm.test('HTTP {row['expected_status']}',()=>pm.response.to.have.status({row['expected_status']}));"]
    if row['status']!=204:
        tests.append('const data = pm.response.json();')
        if path=='/api/auth/login':tests.append("if (data.access_token) pm.environment.set('access_token',data.access_token);")
        if row['method']=='POST':
            for key in ('body_id','meal_log_id','exercise_id'):tests.append(f"if (data.{key}) pm.environment.set('{key}',data.{key});")
        if path.startswith('/api/foods/search'):tests.append("if (data.items && data.items.length) pm.environment.set('food_id',data.items[0].food_id);")
        if path.startswith('/api/exercise-recommendations/weekly'):tests.append("if(data.schedule && data.schedule.length) pm.environment.set('template_id',data.schedule[0].exercises.find(x=>x.exercise_type==='cardio').template_id);")
    item={'name':name,'request':req,'event':[{'listen':'test','script':{'type':'text/javascript','exec':tests}}]}
    if name=='회원가입':
        item['event'].append({'listen':'prerequest','script':{'type':'text/javascript','exec':["const parts = new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Seoul',year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(new Date());", "const p = Object.fromEntries(parts.map(x=>[x.type,x.value])); const day = new Date(`${p.year}-${p.month}-${p.day}T00:00:00Z`);", "for(const [k,v] of Object.entries({today:0,week_start:-6,goal_start:-12,goal_end:79})){const d=new Date(day);d.setUTCDate(d.getUTCDate()+v);pm.environment.set(k,d.toISOString().slice(0,10));}", "pm.environment.set('email','healthtrack-'+Date.now()+'@example.com');", "pm.environment.set('password','ExampleOnly123!');pm.environment.set('new_password','UpdatedExample123!');"]}})
    items.append(item)
collection={'info':{'name':'HealthTrack Backend v3 - Full Scenario','schema':'https://schema.getpostman.com/json/collection/v2.1.0/collection.json','description':'seed-master와 seed-domestic 실행 후 새 예제 계정으로 순서대로 실행합니다. 비밀번호 변경 후 기존 토큰의 401은 정상 검증입니다. 마지막 재설정 요청은 SMTP 설정과 수신한 reset_token, reset_password 환경값이 필요합니다. 자동 시나리오와 별도로 실행하세요.'},'item':items}
(OUT/'HealthTrack.postman_collection.json').write_text(json.dumps(collection,ensure_ascii=False,indent=2))
(OUT/'HealthTrack.postman_environment.json').write_text(json.dumps({'name':'HealthTrack Local v3','values':[{'key':k,'value':'http://127.0.0.1:5000' if k=='base_url' else '', 'enabled':True,'type':'secret' if 'password' in k or 'token' in k else 'default'} for k in ['base_url','email','password','new_password','access_token','reset_token','reset_password','today','week_start','goal_start','goal_end','food_id','template_id','body_id','meal_log_id','exercise_id']],'_postman_variable_scope':'environment'},ensure_ascii=False,indent=2))
print(f'{len(operations)} API operations, {len(items)} Postman requests')
