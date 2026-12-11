import re

from backend.logic import cheat_day_food_options


def test_cheat_food_options_respect_budget_and_exclusions():
    foods=[{'food_id':1,'food_name':'닭가슴살','calories_per_100g':120,'protein_per_100g':24},
           {'food_id':2,'food_name':'샐러드','calories_per_100g':70,'protein_per_100g':2},
           {'food_id':3,'food_name':'제한 음식','calories_per_100g':80,'protein_per_100g':20},
           {'food_id':4,'food_name':'고열량 음식','calories_per_100g':500,'protein_per_100g':20}]
    result=cheat_day_food_options(foods,150,excluded_ids={3})
    assert {item['food_id'] for item in result}=={1,2}
    assert all(item['calories']<=150 for item in result)
    assert cheat_day_food_options(foods,39)==[]


def test_cheat_foods_require_record_and_exclude_restricted_food(client,prepared):
    path='/api/nutrition/cheat-day/foods?date=2026-10-13'
    assert client.get(path,headers=prepared).json['recommended_foods']==[]
    meal={'food_id':101,'amount':100,'meal_type':'lunch','meal_date':'2026-10-13','is_cheat_day':True}
    assert client.post('/api/meal-logs',json=meal,headers=prepared).status_code==201
    result=client.get(path,headers=prepared)
    assert result.status_code==200 and result.json['cheat_day_recorded'] is True
    assert result.json['recommended_foods']
    chosen=result.json['recommended_foods'][0]['food_id']
    assert client.post('/api/food-preferences',json={'preferences':[{'food_id':chosen,'pref_type':'R'}]},headers=prepared).status_code==200
    again=client.get(path,headers=prepared).json
    assert chosen not in [item['food_id'] for item in again['recommended_foods']]
    assert client.get(path).status_code==401


def test_console_reset_link_works_once_and_is_local_only(client,app,auth,caplog):
    app.config['PASSWORD_RESET_DEMO_MODE']=True
    response=client.post('/api/auth/password-reset/request',json={'email':'test@example.com'})
    assert response.status_code==202
    assert 'token' not in response.get_data(as_text=True)
    links=re.findall(r'http://localhost/#/reset\?token=\S+',caplog.text)
    assert len(links)==1
    token=links[0].split('token=',1)[1]
    assert client.post('/api/auth/password-reset/confirm',json={'token':token,'new_password':'NewPassword123!'}).status_code==200
    assert client.post('/api/auth/password-reset/confirm',json={'token':token,'new_password':'OtherPassword123!'}).status_code==400
    assert client.post('/api/auth/login',json={'email':'test@example.com','password':'NewPassword123!'}).status_code==200
    assert client.post('/api/auth/password-reset/request',json={'email':'test@example.com'},environ_base={'REMOTE_ADDR':'198.51.100.1'}).status_code==403


def test_monthly_progress_returns_30_day_trend_and_cold_start(client,auth,prepared):
    month=client.get('/api/progress?period=month',headers=prepared)
    assert month.status_code==200
    assert month.json['period_start']=='2026-09-14' and month.json['period_end']=='2026-10-13'
    assert month.json['weight_trend']==[{'date':'2026-10-07','weight':75.0},{'date':'2026-10-13','weight':74.0}]
    assert len(month.json['goal_trend'])==2 and month.json['weight_change']==-1
    assert month.json['body_fat_change']==-1 and month.json['muscle_change']==0.5
    assert client.get('/api/progress?period=monthly',headers=prepared).json==month.json
    assert client.get('/api/progress?period=monthly',headers=auth).status_code==200


def test_monthly_progress_new_member_is_empty(client):
    credentials={'email':'new@example.com','password':'Password123!','name':'신규'}
    assert client.post('/api/auth/register',json=credentials).status_code==201
    token=client.post('/api/auth/login',json=credentials).json['access_token']
    result=client.get('/api/progress?period=month',headers={'Authorization':'Bearer '+token})
    assert result.status_code==200 and result.json['ready'] is False
    assert result.json['recorded_days']==0 and result.json['weight_trend']==[]
