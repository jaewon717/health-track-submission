import argparse
import hashlib
import json
import platform
import re
import secrets
import sqlite3
import sys
import tempfile
import threading
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from werkzeug.serving import make_server, WSGIRequestHandler
from backend.app import create_app
from backend.db import initialize
from backend.manage import seed_catalog
from scripts.scenario import scenario

class QuietHandler(WSGIRequestHandler):
    def log(self,*args,**kwargs):
        pass

def redact(value):
    if isinstance(value,dict):
        return {k:'[REDACTED]' if k in ('password','access_token','Authorization') else redact(v) for k,v in value.items()}
    if isinstance(value,list): return [redact(v) for v in value]
    return value

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--output',default=str(ROOT/'docs/semester-2/04-backend-completion/evidence/baseline-http-results.json'))
    args=parser.parse_args()
    reference=date(2026,10,13)
    evidence={'transport':'HTTP / 127.0.0.1 / Werkzeug WSGI','started_at':datetime.now(timezone.utc).isoformat(),'reference_date':reference.isoformat(),'python':platform.python_version(),'platform':platform.platform(),'database':'isolated temporary SQLite','requests':[]}
    with tempfile.TemporaryDirectory(prefix='healthtrack-http-') as directory:
        database=Path(directory)/'test.sqlite3'
        initialize(database)
        seed_catalog(database,json.loads((ROOT/'database/demo_catalog.json').read_text()))
        app=create_app({'DATABASE':str(database),'SECRET_KEY':secrets.token_urlsafe(48),'TODAY':lambda:reference})
        server=make_server('127.0.0.1',0,app,request_handler=QuietHandler)
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        token=None
        try:
            calls=[(0,'헬스 체크','GET','/health',None,200),*scenario(reference),(0,'로그아웃 토큰 재사용 차단','GET','/api/users/profile',None,401)]
            for api_id,name,method,path,body,expected in calls:
                headers={'Content-Type':'application/json'}
                if token: headers['Authorization']='Bearer '+token
                req=Request(f'http://127.0.0.1:{server.server_port}'+path,data=json.dumps(body).encode() if body is not None else None,headers=headers,method=method)
                try:
                    with urlopen(req,timeout=10) as result:
                        status,response_headers,content=result.status,dict(result.headers),json.load(result)
                except HTTPError as error:
                    status,response_headers,content=error.code,dict(error.headers),json.load(error)
                if api_id==2 and status==200: token=content['access_token']
                evidence['requests'].append({'api_id':api_id,'name':name,'method':method,'path':path,'request_headers':redact(headers),'request_body':redact(body),'status':status,'expected_status':expected,'response_headers':response_headers,'response':redact(content),'passed':status==expected})
                assert status==expected,(name,status,content)
            by_id={r['api_id']:r for r in evidence['requests'] if r['api_id']}
            assert by_id[9]['response']['recommended_calories']==2364.15
            assert by_id[14]['response']['total_protein']==56
            assert by_id[16]['response']['calories_burned']==370
            assert by_id[18]['response']['weight_change']==-1
            assert by_id[19]['response']['today_exercise_count']==1
            assert by_id[20]['response']['recent_activities']['exercise_streak_days']==1
            assert set(by_id)==set(range(1,21))
            for meal in by_id[12]['response']['meals'].values():
                assert all(item['food_id'] not in (104,106) for item in meal['items'])
            with sqlite3.connect(database) as db:
                assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
                assert db.execute('PRAGMA foreign_key_check').fetchall()==[]
                evidence['row_counts']={name:db.execute(f'SELECT COUNT(*) FROM "{name}"').fetchone()[0] for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name").fetchall()}
            evidence['verified_api_count']=len(by_id)
            evidence['semantic_checks']='calorie, protein, MET, progress, dashboard, streak, food exclusion, SQLite integrity'
            evidence['result']='passed'
        finally:
            server.shutdown()
            thread.join(timeout=5)
            server.server_close()
            app.extensions['engine'].dispose()
            evidence['finished_at']=datetime.now(timezone.utc).isoformat()
            output=Path(args.output)
            output.parent.mkdir(parents=True,exist_ok=True)
            output.write_text(json.dumps(evidence,ensure_ascii=False,indent=2))
    print(f"HTTP: {len(evidence['requests'])} requests passed; {evidence['verified_api_count']}/20 APIs verified")

if __name__=='__main__': main()
