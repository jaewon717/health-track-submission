def test_configured_frontend_can_call_api(client, app):
    app.config['FRONTEND_ORIGIN'] = 'https://healthtrack.example'
    response = client.options('/api/auth/login', headers={
        'Origin': 'https://healthtrack.example',
        'Access-Control-Request-Method': 'POST',
        'Access-Control-Request-Headers': 'content-type',
    })
    assert response.status_code == 200
    assert response.headers['Access-Control-Allow-Origin'] == 'https://healthtrack.example'
    assert 'Content-Type' in response.headers['Access-Control-Allow-Headers']
    failed_login = client.post('/api/auth/login', json={'email': 'none@example.com', 'password': 'Wrong123!'}, headers={'Origin': 'https://healthtrack.example'})
    assert failed_login.headers['Access-Control-Allow-Origin'] == 'https://healthtrack.example'


def test_other_origin_is_not_allowed(client, app):
    app.config['FRONTEND_ORIGIN'] = 'https://healthtrack.example'
    response = client.options('/api/auth/login', headers={
        'Origin': 'https://untrusted.example',
        'Access-Control-Request-Method': 'POST',
    })
    assert response.status_code == 200
    assert 'Access-Control-Allow-Origin' not in response.headers


def test_listed_preview_origin_is_allowed(client, app):
    app.config['FRONTEND_ORIGINS'] = 'https://preview-one.example, https://preview-two.example'
    response = client.options('/api/auth/login', headers={
        'Origin': 'https://preview-two.example',
        'Access-Control-Request-Method': 'POST',
    })
    assert response.status_code == 200
    assert response.headers['Access-Control-Allow-Origin'] == 'https://preview-two.example'
