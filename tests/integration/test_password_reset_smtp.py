import re

import pytest
from sqlalchemy import func, select

from backend import account_support


class Mailbox:
    instances=[]

    def __init__(self, host, port, timeout, **options):
        self.host=host
        self.port=port
        self.timeout=timeout
        self.options=options
        self.tls=False
        self.login_args=None
        self.messages=[]
        self.instances.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def starttls(self, context):
        self.tls=True
        assert context is not None

    def login(self, username, password):
        self.login_args=(username,password)

    def send_message(self, message):
        self.messages.append(message)


@pytest.mark.parametrize('security,port', [('starttls','587'),('ssl','465')])
def test_smtp_email_link_resets_password(client,auth,app,monkeypatch,security,port):
    Mailbox.instances.clear()
    for key,value in {'SMTP_HOST':'smtp.example.test','SMTP_PORT':port,'SMTP_SECURITY':security,
                      'SMTP_FROM':'HealthTrack <noreply@example.test>','SMTP_USERNAME':'sender',
                      'SMTP_PASSWORD':'mail-password','PASSWORD_RESET_URL':'https://healthtrack.example/#/reset'}.items():
        monkeypatch.setenv(key,value)
    monkeypatch.setattr(account_support.smtplib,'SMTP' if security=='starttls' else 'SMTP_SSL',Mailbox)
    app.config['PASSWORD_RESET_DEMO_MODE']=True
    known=client.post('/api/auth/password-reset/request',json={'email':'test@example.com'})
    unknown=client.post('/api/auth/password-reset/request',json={'email':'none@example.com'})
    assert known.status_code==unknown.status_code==202 and known.json==unknown.json
    assert len(Mailbox.instances)==1
    server=Mailbox.instances[0]
    assert (server.host,server.port,server.timeout)==('smtp.example.test',int(port),10)
    assert server.tls==(security=='starttls')
    assert server.login_args==('sender','mail-password')
    assert len(server.messages)==1
    message=server.messages[0]
    assert message['To']=='test@example.com'
    assert '재설정' in message['Subject']
    link=re.search(r'https://healthtrack\.example/#/reset\?token=\S+',message.get_content()).group(0)
    token=link.split('token=',1)[1]
    assert client.post('/api/auth/password-reset/confirm',json={'token':token,'new_password':'NewPassword123!'}).status_code==200
    assert client.post('/api/auth/login',json={'email':'test@example.com','password':'NewPassword123!'}).status_code==200
    assert client.get('/api/users/profile',headers=auth).status_code==401


def test_incomplete_smtp_configuration_is_rejected(client,auth,monkeypatch):
    for key,value in {'SMTP_HOST':'smtp.example.test','SMTP_FROM':'noreply@example.test',
                      'PASSWORD_RESET_URL':'https://healthtrack.example/#/reset',
                      'SMTP_USERNAME':'sender','SMTP_PASSWORD':''}.items():
        monkeypatch.setenv(key,value)
    assert client.post('/api/auth/password-reset/request',json={'email':'test@example.com'}).status_code==503
    monkeypatch.setenv('SMTP_PASSWORD','mail-password')
    monkeypatch.setenv('PASSWORD_RESET_URL','https://healthtrack.example/reset-password')
    assert client.post('/api/auth/password-reset/request',json={'email':'test@example.com'}).status_code==503


def test_smtp_failure_does_not_leave_usable_token(client,auth,app,monkeypatch):
    for key,value in {'SMTP_HOST':'smtp.example.test','SMTP_FROM':'noreply@example.test',
                      'PASSWORD_RESET_URL':'https://healthtrack.example/#/reset'}.items():
        monkeypatch.setenv(key,value)

    class FailingMailbox(Mailbox):
        def send_message(self, message):
            raise OSError('mail transport unavailable')

    monkeypatch.setattr(account_support.smtplib,'SMTP',FailingMailbox)
    result=client.post('/api/auth/password-reset/request',json={'email':'test@example.com'})
    assert result.status_code==202
    with app.extensions['sessions']() as session:
        table=app.extensions['tables']['PasswordReset']
        assert session.execute(select(func.count()).select_from(table)).scalar_one()==0
    assert client.post('/api/auth/login',json={'email':'test@example.com','password':'Password123!'}).status_code==200
