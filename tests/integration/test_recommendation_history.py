from sqlalchemy import insert


def test_regenerating_meal_plan_uses_recent_history(client, prepared, app):
    import json
    from pathlib import Path
    from backend.meal_planner import CATALOG
    ids = {i for values in CATALOG.values() for i in values}
    source = Path(__file__).resolve().parents[2] / 'database/domestic_catalog.json'
    keys = set(app.extensions['tables']['Food'].c.keys())
    foods = [{k:v for k,v in f.items() if k in keys} for f in json.loads(source.read_text())['foods'] if f['food_id'] in ids]
    with app.extensions['sessions']() as session:
        session.execute(insert(app.extensions['tables']['Food']), foods)
        session.commit()

    first = client.post(
        '/api/meal-recommendations/generate',
        json={'date': '2026-10-13'},
        headers=prepared,
    )
    second = client.post(
        '/api/meal-recommendations/generate',
        json={'date': '2026-10-13'},
        headers=prepared,
    )
    assert first.status_code == second.status_code == 200

    def selected_ids(result):
        return {
            item['food_id']
            for meal in result.get_json()['meals'].values()
            for item in meal['items']
        }

    assert selected_ids(first) != selected_ids(second)
