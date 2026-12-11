from pathlib import Path

MEAL = {'meal_date': '2026-10-13', 'meal_type': 'lunch', 'food_id': 102, 'amount': 200}
EXERCISE = {'template_id': 2, 'duration': 60, 'sets': 4, 'reps': 12, 'weight': 40, 'exercise_date': '2026-10-13'}


def test_same_key_retries_only_save_one_meal(client, prepared):
    headers = {**prepared, 'Idempotency-Key': 'meal-retry-key-0001'}
    first = client.post('/api/meal-logs', json=MEAL, headers=headers)
    second = client.post('/api/meal-logs', json=MEAL, headers=headers)
    assert first.status_code == second.status_code == 201
    assert first.json['meal_log_id'] == second.json['meal_log_id']
    assert len(client.get('/api/meal-logs?date=2026-10-13', headers=prepared).json['logs']) == 1
    changed = client.post('/api/meal-logs', json={**MEAL, 'amount': 100}, headers=headers)
    assert changed.status_code == 409


def test_same_key_retries_only_save_one_exercise(client, prepared):
    headers = {**prepared, 'Idempotency-Key': 'exercise-retry-key-0001'}
    first = client.post('/api/exercise-logs', json=EXERCISE, headers=headers)
    second = client.post('/api/exercise-logs', json=EXERCISE, headers=headers)
    assert first.status_code == second.status_code == 201
    assert first.json['exercise_id'] == second.json['exercise_id']
    assert len(client.get('/api/exercise-logs?date=2026-10-13', headers=prepared).json['logs']) == 1
    changed = client.post('/api/exercise-logs', json={**EXERCISE, 'duration': 30}, headers=headers)
    assert changed.status_code == 409


def test_dashboard_label_matches_rolling_report():
    source = (Path(__file__).resolve().parents[2] / 'frontend/assets/pages.js').read_text()
    assert "summary('최근 7일 운동'" in source
    assert "summary('이번 주 운동'" not in source
