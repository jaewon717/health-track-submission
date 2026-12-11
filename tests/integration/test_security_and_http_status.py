from sqlalchemy import select


MEAL = {'food_id': 102, 'amount': 200, 'meal_type': 'lunch', 'meal_date': '2026-10-13'}


def test_other_users_meal_cannot_be_read_or_changed(client, app, auth):
    member_b = {'email': 'member-b@example.com', 'password': 'Password123!', 'name': '회원 B'}
    registered = client.post('/api/auth/register', json=member_b)
    assert registered.status_code == 201
    member_b_id = registered.json['user_id']
    login = client.post('/api/auth/login', json=member_b)
    assert login.status_code == 200
    member_b_auth = {'Authorization': f"Bearer {login.json['access_token']}"}

    created = client.post('/api/meal-logs', json=MEAL, headers=member_b_auth)
    assert created.status_code == 201
    meal_id = created.json['meal_log_id']

    # 조회 API는 user_id 쿼리 값을 소유권 근거로 사용하지 않습니다.
    other_read = client.get(f'/api/meal-logs?date=2026-10-13&user_id={member_b_id}', headers=auth)
    assert other_read.status_code == 404
    assert 'logs' not in other_read.json
    assert client.patch(f'/api/meal-logs/{meal_id}', json={'amount': 500}, headers=auth).status_code == 404
    assert client.get('/api/meal-logs?date=2026-10-13').status_code == 401
    assert client.patch(f'/api/meal-logs/{meal_id}', json={'amount': 500}).status_code == 401

    meal = app.extensions['tables']['MealLog']
    with app.extensions['sessions']() as session:
        saved = session.execute(select(meal).where(meal.c.meal_log_id == meal_id)).mappings().one()
        assert saved['user_id'] == member_b_id
        assert saved['amount'] == 200
    own_read = client.get('/api/meal-logs?date=2026-10-13', headers=member_b_auth)
    assert own_read.status_code == 200
    assert own_read.json['logs'][0]['meal_log_id'] == meal_id


def test_registration_and_login_status_codes(client):
    credentials = {'email': 'status@example.com', 'password': 'Password123!', 'name': '상태 코드'}
    assert client.post('/api/auth/register', json=credentials).status_code == 201
    assert client.post('/api/auth/register', json={**credentials, 'email': 'invalid'}).status_code == 400
    assert client.post('/api/auth/login', json=credentials).status_code == 200
    assert client.post('/api/auth/login', json={**credentials, 'email': 'invalid'}).status_code == 400
    assert client.post('/api/auth/login', json={**credentials, 'password': 'WrongPassword123!'}).status_code == 401


def test_meal_create_and_read_status_codes(client, auth):
    assert client.post('/api/meal-logs', json=MEAL).status_code == 401
    assert client.get('/api/meal-logs?date=2026-10-13').status_code == 401
    assert client.post('/api/meal-logs', json={**MEAL, 'amount': -10}, headers=auth).status_code == 400
    assert client.get('/api/meal-logs?date=not-a-date', headers=auth).status_code == 400
    assert client.get('/api/meal-logs?date=2026-10-13', headers=auth).status_code == 404

    created = client.post('/api/meal-logs', json=MEAL, headers=auth)
    assert created.status_code == 201
    read = client.get('/api/meal-logs?date=2026-10-13', headers=auth)
    assert read.status_code == 200
    assert read.json['logs'][0]['meal_log_id'] == created.json['meal_log_id']
