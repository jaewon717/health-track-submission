def test_frontend_entry_and_assets(client):
    response = client.get('/')
    assert response.status_code == 200
    assert 'lang="ko"' in response.get_data(as_text=True)
    for path, content in [('/assets/app.js', 'javascript'), ('/assets/app.css', 'css'), ('/assets/logo.svg', 'svg')]:
        result = client.get(path)
        assert result.status_code == 200
        assert content in result.content_type
    assert client.get('/assets/../../.env').status_code == 404


def test_preferences_have_stable_ids_for_frontend(client, prepared):
    foods = client.get('/api/foods/search?query=곡류', headers=prepared).get_json()['items']
    fid = foods[0]['food_id']
    assert client.post('/api/food-preferences', json={'preferences': [{'food_id': fid, 'pref_type': 'P'}]}, headers=prepared).status_code == 200
    data = client.get('/api/users/mypage', headers=prepared).get_json()
    assert data['food_preference_items'] == [{'food_id': fid, 'food_name': foods[0]['food_name'], 'pref_type': 'P'}]
    assert client.delete(f'/api/food-preferences/{fid}', headers=prepared).status_code == 204
    assert client.get('/api/users/mypage', headers=prepared).get_json()['food_preference_items'] == []
