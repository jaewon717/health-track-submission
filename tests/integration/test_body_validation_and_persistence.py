from datetime import date

import pytest
from sqlalchemy import select


VALID_BODY = {
    'height': 175,
    'weight': 75,
    'body_fat_rate': 20,
    'muscle_mass': 32,
    'age': 24,
    'sex': 'male',
    'measured_date': '2026-10-13',
}


@pytest.mark.parametrize('field,bad_value', [
    ('height', -100), ('height', 0), ('height', 3000), ('height', 'abc'),
    ('weight', -100), ('weight', 0), ('weight', 3000), ('weight', 'abc'),
])
def test_invalid_body_request_returns_400_without_insert(client, app, auth, field, bad_value):
    result = client.post('/api/body-composition', json={**VALID_BODY, field: bad_value}, headers=auth)
    assert result.status_code == 400
    assert field in result.get_json()['error']

    # 별도 SQLAlchemy 세션에서 조회해 잘못된 입력이 저장되지 않았음을 확인합니다.
    body = app.extensions['tables']['BodyComposition']
    with app.extensions['sessions']() as session:
        assert session.execute(select(body.c.body_id)).all() == []


def test_meal_post_is_committed_and_get_returns_same_values(client, app, auth):
    request_data = {
        'food_id': 102,
        'amount': 200,
        'meal_type': 'lunch',
        'meal_date': '2026-10-13',
        'is_cheat_day': True,
    }
    created = client.post('/api/meal-logs', json=request_data, headers=auth)
    assert created.status_code == 201, created.get_json()
    identifier = created.get_json()['meal_log_id']

    meal = app.extensions['tables']['MealLog']
    with app.extensions['sessions']() as session:
        stored = session.execute(select(meal).where(meal.c.meal_log_id == identifier)).mappings().one()
        assert stored['food_id'] == request_data['food_id']
        assert stored['amount'] == pytest.approx(request_data['amount'])
        assert stored['meal_type'] == request_data['meal_type']
        assert stored['meal_date'] == date.fromisoformat(request_data['meal_date'])
        assert bool(stored['is_cheat_day']) is True
        assert stored['calories'] == pytest.approx(278)

    fetched = client.get('/api/meal-logs?date=2026-10-13', headers=auth)
    assert fetched.status_code == 200
    record = next(item for item in fetched.get_json()['logs'] if item['meal_log_id'] == identifier)
    for key in ('food_id', 'amount', 'meal_type', 'meal_date', 'is_cheat_day'):
        assert record[key] == request_data[key]
    assert record['calories'] == pytest.approx(stored['calories'])


def test_exercise_post_is_committed_and_get_returns_same_values(client, app, auth):
    assert client.post('/api/body-composition', json=VALID_BODY, headers=auth).status_code == 201
    request_data = {
        'template_id': 1,
        'duration': 30,
        'distance': 3,
        'heart_rate': 130,
        'exercise_date': '2026-10-13',
    }
    created = client.post('/api/exercise-logs', json=request_data, headers=auth)
    assert created.status_code == 201, created.get_json()
    identifier = created.get_json()['exercise_id']

    exercise = app.extensions['tables']['ExerciseLog']
    with app.extensions['sessions']() as session:
        stored = session.execute(select(exercise).where(exercise.c.exercise_id == identifier)).mappings().one()
        assert stored['template_id'] == request_data['template_id']
        assert stored['duration'] == pytest.approx(request_data['duration'])
        assert stored['distance'] == pytest.approx(request_data['distance'])
        assert stored['heart_rate'] == request_data['heart_rate']
        assert stored['exercies_date'] == date.fromisoformat(request_data['exercise_date'])
        assert stored['body_weight_kg'] == pytest.approx(75)
        assert stored['calories_burned'] == pytest.approx(225)

    fetched = client.get('/api/exercise-logs?date=2026-10-13', headers=auth)
    assert fetched.status_code == 200
    record = next(item for item in fetched.get_json()['logs'] if item['exercise_id'] == identifier)
    for key in request_data:
        assert record[key] == request_data[key]
    assert record['calories_burned'] == pytest.approx(stored['calories_burned'])
