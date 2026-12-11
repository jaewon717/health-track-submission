import json
import platform
import re
import secrets
import sqlite3
import sys
import tempfile
import threading
from datetime import date,datetime,timezone
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.error import HTTPError

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from werkzeug.serving import make_server,WSGIRequestHandler
from backend.app import create_app
from backend.db import initialize
from backend.manage import seed_catalog
from scripts.verify_http import redact

class Quiet(WSGIRequestHandler):
    def log(self,*args,**kwargs):pass


def main():
    output=ROOT/'docs/semester-2/05-domestic-training/evidence'
    output.mkdir(parents=True,exist_ok=True)
    evidence={'started_at':datetime.now(timezone.utc).isoformat(),'reference_date':'2026-10-13','transport':'real HTTP loopback / Werkzeug','python':platform.python_version(),'requests':[]}
    with tempfile.TemporaryDirectory(prefix='healthtrack-v3-') as directory:
        db=Path(directory)/'test.sqlite3'; initialize(db)
        seed_catalog(db,json.loads((ROOT/'database/master_catalog.json').read_text()),deactivate_demo=True)
        seed_catalog(db,json.loads((ROOT/'database/domestic_catalog.json').read_text()))
        sent=[]
        app=create_app({'DATABASE':str(db),'SECRET_KEY':secrets.token_urlsafe(48),'TODAY':lambda:date(2026,10,13),'PASSWORD_RESET_SENDER':lambda email,value:sent.append(value)})
        server=make_server('127.0.0.1',0,app,request_handler=Quiet)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        token=None
        def call(name,method,path,body=None,status=200):
            nonlocal token
            headers={'Content-Type':'application/json'}
            if token:headers['Authorization']='Bearer '+token
            req=Request(f'http://127.0.0.1:{server.server_port}'+path,data=json.dumps(body).encode() if body is not None else None,headers=headers,method=method)
            try:
                with urlopen(req,timeout=15) as result:
                    actual=result.status; raw=result.read(); result_headers=dict(result.headers)
            except HTTPError as error:
                actual=error.code;raw=error.read();result_headers=dict(error.headers)
            content=json.loads(raw) if raw else None
            if path=='/api/auth/login' and actual==200:token=content['access_token']
            evidence['requests'].append({'name':name,'method':method,'path':path,'request_body':redact(body),'request_headers':redact(headers),'status':actual,'expected_status':status,'response':redact(content),'response_headers':result_headers,'passed':actual==status})
            assert actual==status,(name,actual,content)
            return content
        try:
            call('서버 확인','GET','/health')
            user={'email':'completion@example.com','password':'ExampleOnly123!','name':'통합 검증'}
            call('회원가입','POST','/api/auth/register',user,201)
            call('로그인','POST','/api/auth/login',user)
            call('프로필','GET','/api/users/profile')
            assert call('신규 회원 대시보드','GET','/api/dashboard/summary')['ready'] is False
            assert call('신규 회원 칼로리','GET','/api/nutrition/recommended-calories')['recommended_calories'] is None
            body={'height':175,'weight':75,'body_fat_rate':20,'muscle_mass':32,'age':24,'sex':'male','measured_date':'2026-10-07'}
            first=call('이전 체성분','POST','/api/body-composition',body,201)
            second=call('현재 체성분','POST','/api/body-composition',{**body,'weight':74,'body_fat_rate':19,'muscle_mass':32.5,'measured_date':'2026-10-13'},201)
            call('목표','POST','/api/goals',{'goal_type':'diet','target_weight':68,'start_date':'2026-10-01','end_date':'2026-12-31','weekly_exercise_target':3},201)
            call('활동량 자동 BMR','POST','/api/activity',{'activity_level':'moderate'},201)
            call('체성분 조회','GET','/api/body-composition?limit=6')
            assert call('자동 칼로리','GET','/api/nutrition/recommended-calories')['recommended_calories']==2364.15
            call('영양소 목표','GET','/api/nutrition/nutrient-goals')
            foods=call('실제 음식 검색','GET','/api/foods/search?query=chicken&limit=5')['items']
            korean=call('국내 상품 검색','GET','/api/foods/search?market=KR&query='+__import__('urllib.parse',fromlist=['quote']).quote('햇반'))['items']
            assert korean and korean[0]['market']=='KR'
            fid=korean[0]['food_id']
            call('선호 등록','POST','/api/food-preferences',{'preferences':[{'food_id':fid,'pref_type':'P'}]})
            call('식단 추천','POST','/api/meal-recommendations/generate',{'date':'2026-10-13'})
            meal=call('치트데이 식단 기록','POST','/api/meal-logs',{'food_id':fid,'amount':200,'meal_date':'2026-10-13','meal_type':'lunch','is_cheat_day':True},201)
            call('식단 조회','GET','/api/meal-logs?date=2026-10-13')
            call('치트데이 안내','GET','/api/nutrition/cheat-day?date=2026-10-13')
            call('운동 검색','GET','/api/exercises/search?query='+__import__('urllib.parse',fromlist=['quote']).quote('걷기'))
            call('운동 추천','GET','/api/exercise-recommendations')
            routine=call('주간 운동 루틴','GET','/api/exercise-recommendations/weekly?days=3&session_minutes=60')
            tid=next(x['template_id'] for x in routine['schedule'][0]['exercises'] if x['exercise_type']=='cardio')
            exercise=call('거리 심박수 운동 기록','POST','/api/exercise-logs',{'template_id':tid,'duration':30,'distance':3,'heart_rate':130,'exercise_date':'2026-10-13'},201)
            call('운동 조회','GET','/api/exercise-logs?date=2026-10-13')
            call('진행도','GET','/api/progress?period=weekly')
            report=call('주간 피드백 리포트','GET','/api/reports/weekly')
            assert report['exercise']['count']==1 and report['body_changes']['weight']==-1
            call('완료된 대시보드','GET','/api/dashboard/summary')
            call('마이페이지','GET','/api/users/mypage')
            call('식단 수정','PATCH',f"/api/meal-logs/{meal['meal_log_id']}",{'amount':100,'is_cheat_day':False})
            call('운동 수정','PATCH',f"/api/exercise-logs/{exercise['exercise_id']}",{'distance':4,'heart_rate':140,'duration':40})
            call('체성분 수정','PATCH',f"/api/body-composition/{second['body_id']}",{'weight':73.5})
            call('프로필 수정','PATCH','/api/users/profile',{'name':'수정 사용자'})
            call('선호 해제','DELETE',f'/api/food-preferences/{fid}',status=204)
            call('식단 삭제','DELETE',f"/api/meal-logs/{meal['meal_log_id']}",status=204)
            call('운동 삭제','DELETE',f"/api/exercise-logs/{exercise['exercise_id']}",status=204)
            call('체성분 삭제','DELETE',f"/api/body-composition/{second['body_id']}",status=204)
            call('비밀번호 변경','PATCH','/api/users/password',{'current_password':'ExampleOnly123!','new_password':'UpdatedExample123!'})
            call('기존 토큰 무효화','GET','/api/users/profile',status=401)
            call('새 비밀번호 로그인','POST','/api/auth/login',{'email':user['email'],'password':'UpdatedExample123!'})
            call('로그아웃','POST','/api/auth/logout')
            call('로그아웃 재사용 차단','GET','/api/users/profile',status=401)
            call('게스트 체험','GET','/api/demo/summary')
            call('비밀번호 재설정 요청','POST','/api/auth/password-reset/request',{'email':user['email']},202)
            assert sent
            call('비밀번호 재설정 확인','POST','/api/auth/password-reset/confirm',{'token':sent[-1],'new_password':'ResetExample123!'})
            call('재설정 후 로그인','POST','/api/auth/login',{'email':user['email'],'password':'ResetExample123!'})
            registered={(m,re.sub(r'<int:[^>]+>','{id}',rule.rule)) for rule in app.url_map.iter_rules() if rule.rule.startswith('/api/') for m in rule.methods-{'HEAD','OPTIONS'}}
            called={(r['method'],re.sub(r'/\d+$','/{id}',r['path'].split('?')[0])) for r in evidence['requests'] if r['path'].startswith('/api/') and r['status']<400}
            assert registered==called,(registered-called)
            evidence.update(result='passed',verified_api_count=len(called),registered_api_count=len(registered))
            with sqlite3.connect(db) as connection:
                assert connection.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
                assert connection.execute('PRAGMA foreign_key_check').fetchall()==[]
        finally:
            server.shutdown();thread.join(timeout=5);server.server_close();app.extensions['engine'].dispose()
            evidence['finished_at']=datetime.now(timezone.utc).isoformat()
            # Mask password-change fields in addition to login credentials.
            for row in evidence['requests']:
                if isinstance(row['request_body'],dict):
                    for key in ('current_password','new_password','token'):
                        if key in row['request_body']:row['request_body'][key]='[REDACTED]'
            (output/'http-results.json').write_text(json.dumps(evidence,ensure_ascii=False,indent=2))
    print(f"{len(evidence['requests'])} HTTP requests passed; {evidence['verified_api_count']} APIs verified")

if __name__=='__main__':main()
