"""Run six isolated exploratory checks without changing the development database."""

import json
import tempfile
from contextlib import contextmanager
from datetime import date
from pathlib import Path

from backend.app import create_app
from backend.db import initialize
from backend.manage import seed_catalog


ROOT = Path(__file__).resolve().parents[2]
TODAY = date(2026, 10, 13)
MEAL = {'food_id': 102, 'amount': 100, 'meal_type': 'lunch', 'meal_date': '2026-10-13'}
EXERCISE = {'template_id': 1, 'duration': 30, 'exercise_date': '2026-10-13'}


@contextmanager
def isolated_client():
    with tempfile.TemporaryDirectory(prefix='healthtrack-six-') as directory:
        db = Path(directory) / 'check.sqlite3'
        initialize(db)
        seed_catalog(db, json.loads((ROOT / 'database/demo_catalog.json').read_text()))
        app = create_app({
            'TESTING': True,
            'DATABASE': str(db),
            'SECRET_KEY': 'exploratory-test-only-secret-key-1234567890',
            'BCRYPT_ROUNDS': 4,
            'TODAY': lambda: TODAY,
        })
        try:
            client = app.test_client()
            credentials = {'email': 'explore@example.test', 'password': 'Password123!', 'name': '검증'}
            assert client.post('/api/auth/register', json=credentials).status_code == 201
            token = client.post('/api/auth/login', json=credentials).json['access_token']
            headers = {'Authorization': f'Bearer {token}'}
            records = [
                ('/api/goals', {'goal_type': 'diet', 'target_weight': 68, 'start_date': '2026-10-01', 'end_date': '2026-12-31', 'weekly_exercise_target': 4}),
                ('/api/body-composition', {'height': 175, 'weight': 75, 'body_fat_rate': 20, 'muscle_mass': 32, 'age': 24, 'sex': 'male', 'measured_date': '2026-10-07'}),
                ('/api/body-composition', {'height': 175, 'weight': 74, 'body_fat_rate': 19, 'muscle_mass': 32.5, 'age': 24, 'sex': 'male', 'measured_date': '2026-10-13'}),
                ('/api/activity', {'activity_level': 'moderate'}),
            ]
            for path, data in records:
                response = client.post(path, json=data, headers=headers)
                assert response.status_code == 201, (path, response.json)
            yield client, headers
        finally:
            app.extensions['engine'].dispose()


def main():
    results = {}

    with isolated_client() as (client, headers):
        meal_statuses = [client.post('/api/meal-logs', json=MEAL, headers=headers).status_code for _ in range(2)]
        exercise_statuses = [client.post('/api/exercise-logs', json=EXERCISE, headers=headers).status_code for _ in range(2)]
        meals = client.get('/api/meal-logs?date=2026-10-13', headers=headers).json
        exercises = client.get('/api/exercise-logs?date=2026-10-13', headers=headers).json
        results['S1_duplicate_api_post'] = {
            'meal_statuses': meal_statuses,
            'meal_record_count': len(meals['logs']),
            'meal_total_calories': meals['total_calories'],
            'exercise_statuses': exercise_statuses,
            'exercise_record_count': len(exercises['logs']),
        }

    with isolated_client() as (client, headers):
        for day, amount in [('2026-10-11', 100), ('2026-10-12', 200)]:
            assert client.post('/api/meal-logs', json={**MEAL, 'meal_date': day, 'amount': amount}, headers=headers).status_code == 201
        sunday = client.get('/api/reports/weekly?end_date=2026-10-11', headers=headers).json
        monday = client.get('/api/reports/weekly?end_date=2026-10-12', headers=headers).json
        results['S2_week_boundary'] = {
            'sunday_period': [sunday['start_date'], sunday['end_date']],
            'sunday_calories': sunday['nutrition']['actual']['calories'],
            'monday_period': [monday['start_date'], monday['end_date']],
            'monday_calories': monday['nutrition']['actual']['calories'],
        }

    with isolated_client() as (client, headers):
        recorded = client.post('/api/body-composition', json={
            'height': 175, 'weight': 76, 'body_fat_rate': 20, 'muscle_mass': 32,
            'age': 24, 'sex': 'male', 'measured_date': '2026-10-09',
        }, headers=headers)
        assert recorded.status_code == 201
        latest = client.get('/api/body-composition?limit=1', headers=headers).json
        month = client.get('/api/progress?period=month', headers=headers).json
        results['S3_backdated_body'] = {
            'latest_date': latest['records'][0]['measured_date'],
            'latest_weight': latest['records'][0]['weight'],
            'trend': month['weight_trend'],
            'weight_change': month['weight_change'],
        }

    with isolated_client() as (client, headers):
        first = client.post('/api/meal-recommendations/generate', json={'date': TODAY.isoformat()}, headers=headers)
        assert first.status_code == 200, first.json
        excluded_id = first.json['meals']['breakfast']['items'][0]['food_id']
        preference = client.post('/api/food-preferences', json={'preferences': [{'food_id': excluded_id, 'pref_type': 'R'}]}, headers=headers)
        second = client.post('/api/meal-recommendations/generate', json={'date': TODAY.isoformat()}, headers=headers)
        second_ids = [item['food_id'] for meal in second.json['meals'].values() for item in meal['items']]
        results['S4_preference_change'] = {
            'preference_status': preference.status_code,
            'new_recommendation_status': second.status_code,
            'restricted_id': excluded_id,
            'restricted_id_in_new_recommendation': excluded_id in second_ids,
        }

    with isolated_client() as (client, headers):
        first_preferences = [{'food_id': food_id, 'pref_type': 'R'} for food_id in range(101, 106)]
        assert client.post('/api/food-preferences', json={'preferences': first_preferences}, headers=headers).status_code == 200
        one = client.post('/api/meal-recommendations/generate', json={'date': TODAY.isoformat()}, headers=headers)
        one_ids = sorted({item['food_id'] for meal in one.json['meals'].values() for item in meal['items']}) if one.status_code == 200 else []
        assert client.post('/api/food-preferences', json={'preferences': [{'food_id': 106, 'pref_type': 'R'}]}, headers=headers).status_code == 200
        none = client.post('/api/meal-recommendations/generate', json={'date': TODAY.isoformat()}, headers=headers)
        results['S5_small_catalog'] = {
            'one_valid_status': one.status_code,
            'one_valid_selected_ids': one_ids,
            'all_restricted_status': none.status_code,
            'all_restricted_message': none.json.get('error'),
        }

    with isolated_client() as (client, headers):
        created = client.post('/api/meal-logs', json={**MEAL, 'amount': 200}, headers=headers)
        assert created.status_code == 201
        identifier = created.json['meal_log_id']

        def summaries():
            dashboard = client.get('/api/dashboard/summary', headers=headers).json
            report = client.get('/api/reports/weekly', headers=headers).json
            return [dashboard['today_calories_intake'], report['nutrition']['actual']['calories']]

        before = summaries()
        patched = client.patch(f'/api/meal-logs/{identifier}', json={'amount': 100}, headers=headers)
        after_patch = summaries()
        deleted = client.delete(f'/api/meal-logs/{identifier}', headers=headers)
        after_delete = summaries()
        results['S6_aggregate_after_crud'] = {
            'before': before,
            'patch_status': patched.status_code,
            'after_patch': after_patch,
            'delete_status': deleted.status_code,
            'after_delete': after_delete,
        }

    output = ROOT / 'docs/semester-2/07-testing-and-debugging/evidence/six-scenario-exploration.json'
    output.write_text(json.dumps(results, ensure_ascii=False, indent=2))
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
