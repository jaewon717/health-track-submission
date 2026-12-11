import sqlite3


def test_food_search_index_tracks_insert_update_delete(app, client, auth):
    path = app.config['DATABASE']
    with sqlite3.connect(path) as db:
        db.execute(
            "INSERT INTO Food (food_id, food_name, original_name, brand, is_active) "
            "VALUES (900001, '색인검증닭가슴살', '색인검증원본', '색인검증상표', 1)"
        )
    assert client.get('/api/foods/search?query=색인검증닭가슴살', headers=auth).json['total'] == 1
    assert client.get('/api/foods/search?query=색인검증원본', headers=auth).json['total'] == 1
    with sqlite3.connect(path) as db:
        db.execute("UPDATE Food SET food_name='색인검증두부' WHERE food_id=900001")
    assert client.get('/api/foods/search?query=색인검증닭가슴살', headers=auth).json['total'] == 0
    assert client.get('/api/foods/search?query=색인검증두부', headers=auth).json['total'] == 1
    with sqlite3.connect(path) as db:
        db.execute("DELETE FROM Food WHERE food_id=900001")
    assert client.get('/api/foods/search?query=색인검증두부', headers=auth).json['total'] == 0
