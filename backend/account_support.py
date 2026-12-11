import hashlib
import os
import secrets
import smtplib
import ssl
import time
from collections import defaultdict, deque
from email.message import EmailMessage
from urllib.parse import urlencode, urlparse, urlunparse
import bcrypt
from flask import g, request
from sqlalchemy import select, insert, update, delete
from .validation import require, email_value, string


def smtp_settings():
    host=os.getenv('SMTP_HOST','').strip()
    sender=os.getenv('SMTP_FROM','').strip()
    base=os.getenv('PASSWORD_RESET_URL','').strip()
    username=os.getenv('SMTP_USERNAME','').strip()
    password=os.getenv('SMTP_PASSWORD','')
    security=os.getenv('SMTP_SECURITY','starttls').lower()
    port_text=os.getenv('SMTP_PORT','465' if security=='ssl' else '587')
    parsed=urlparse(base)
    require(host and sender and parsed.scheme=='https' and parsed.netloc and parsed.fragment=='/reset' and not parsed.query,
            '비밀번호 재설정 메일 환경이 설정되지 않았습니다.',503)
    require(bool(username)==bool(password),'SMTP 계정과 비밀번호를 함께 설정해 주세요.',503)
    require(security in ('starttls','ssl') and port_text.isascii() and port_text.isdigit() and 1<=int(port_text)<=65535,
            'SMTP 보안 방식 또는 포트 설정이 올바르지 않습니다.',503)
    return {'host':host,'sender':sender,'base':parsed,'username':username,'password':password,
            'security':security,'port':int(port_text)}


def smtp_sender(email, token):
    settings=smtp_settings()
    link=urlunparse(settings['base']._replace(fragment='/reset?'+urlencode({'token':token})))
    message=EmailMessage()
    message['Subject']='HealthTrack 비밀번호 재설정'
    message['From']=settings['sender']
    message['To']=email
    message.set_content('15분 이내에 아래 링크에서 비밀번호를 재설정해 주세요.\n\n'+link+'\n\n본인이 요청하지 않았다면 이 메일을 무시해 주세요.')
    context=ssl.create_default_context()
    connection=smtplib.SMTP_SSL if settings['security']=='ssl' else smtplib.SMTP
    options={'context':context} if settings['security']=='ssl' else {}
    with connection(settings['host'],settings['port'],timeout=10,**options) as server:
        if settings['security']=='starttls':
            server.starttls(context=context)
        if settings['username']:
            server.login(settings['username'],settings['password'])
        server.send_message(message)


def register_account_support(app, services):
    tables=services['tables'];response=services['response'];payload=services['payload'];one=services['one']
    attempts=defaultdict(deque)
    @app.before_request
    def account_rate_limit():
        if request.path not in ('/api/auth/login','/api/auth/password-reset/request','/api/auth/password-reset/confirm'):return
        now=time.monotonic();key=(request.remote_addr,request.path)
        # Bound memory and avoid trusting client supplied forwarding headers.
        for k in list(attempts):
            while attempts[k] and attempts[k][0]<now-900:attempts[k].popleft()
            if not attempts[k]:del attempts[k]
        require(len(attempts)<10000 or key in attempts,'요청이 많습니다. 잠시 후 다시 시도해 주세요.',429)
        bucket=attempts[key]
        require(len(bucket)<20,'요청이 많습니다. 15분 후 다시 시도해 주세요.',429)
        bucket.append(now)

    @app.post('/api/auth/password-reset/request')
    def reset_request():
        email=email_value(payload())
        sender=app.config.get('PASSWORD_RESET_SENDER')
        smtp_configured=all(os.getenv(key) for key in ('SMTP_HOST','SMTP_FROM','PASSWORD_RESET_URL'))
        demo_mode=sender is None and not smtp_configured and app.config['PASSWORD_RESET_DEMO_MODE']
        if sender is None:
            if smtp_configured:
                smtp_settings()
                sender=smtp_sender
            elif demo_mode:
                require(request.remote_addr in ('127.0.0.1','::1') and urlparse(request.host_url).hostname in ('127.0.0.1','localhost','::1'), '로컬 시연 환경에서만 사용할 수 있습니다.',403)
                def sender(_email,token):
                    link=request.host_url.rstrip('/')+'/#/reset?'+urlencode({'token':token})
                    app.logger.warning('HealthTrack local demo password reset URL: %s',link)
            else:
                require(False,'비밀번호 재설정 메일 환경이 설정되지 않았습니다.',503)
        user=one(select(tables['User']).where(tables['User'].c.email==email),required=False)
        if user:
            token=secrets.token_urlsafe(32);hashed=hashlib.sha256(token.encode()).hexdigest();t=tables['PasswordReset']
            g.db.execute(delete(t).where(t.c.user_id==user['user_id']))
            g.db.execute(insert(t).values(user_id=user['user_id'],token_hash=hashed,expires_at=int(time.time())+900,used=False))
            try:sender(email,token)
            except Exception as error:
                g.db.rollback();app.logger.error('Password reset delivery failed: %s',type(error).__name__)
                # Do not reveal whether an account exists when delivery fails.
            else:g.db.commit()
        message='등록된 이메일이면 서버 터미널에 재설정 링크가 출력됩니다.' if demo_mode else '등록된 이메일이면 재설정 안내를 발송합니다.'
        return response({'message':message}),202

    @app.post('/api/auth/password-reset/confirm')
    def reset_confirm():
        data=payload();token=string(data,'token',256,20)
        raw=services['password']({'password':data.get('new_password')},True)
        table=tables['PasswordReset'];hashed=hashlib.sha256(token.encode()).hexdigest();now=int(time.time())
        record=one(select(table).where(table.c.token_hash==hashed,table.c.used==False,table.c.expires_at>now),required=False)
        require(record is not None,'유효하지 않거나 만료된 재설정 요청입니다.')
        changed=g.db.execute(update(table).where(table.c.reset_id==record['reset_id'],table.c.used==False,table.c.expires_at>now).values(used=True))
        require(changed.rowcount==1,'이미 사용된 재설정 요청입니다.')
        user=tables['User']
        g.db.execute(update(user).where(user.c.user_id==record['user_id']).values(password_hash=bcrypt.hashpw(raw,bcrypt.gensalt(app.config['BCRYPT_ROUNDS'])).decode(),auth_version=user.c.auth_version+1))
        g.db.execute(delete(table).where(table.c.user_id==record['user_id']))
        g.db.commit()
        return response({'message':'비밀번호가 재설정되었습니다. 다시 로그인해 주세요.','reauthentication_required':True})

    @app.get('/api/demo/summary')
    def demo_summary():
        return response({'is_demo':True,'read_only':True,'message':'게스트 체험용 예시 데이터입니다. 개인 기록은 회원가입 후 저장합니다.','today_calories_intake':1800,'today_calories_burned':200,'today_exercise_count':1,'recommended_calories':2200,'sample_profile':{'goal_type':'maintain','weight':70},'sample_meals':[{'meal_type':'lunch','food_name':'비빔밥','calories':600}]})
