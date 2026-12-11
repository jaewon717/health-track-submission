def test_weekly_volume_recalculates_after_edit_delete_and_scopes_user(client,prepared,app):
    import json
    from pathlib import Path
    from backend.manage import seed_catalog
    seed_catalog(app.config['DATABASE'],json.loads(Path('database/exercise_library.json').read_text()))
    path='/api/reports/weekly?end_date=2026-10-13'
    assert client.post('/api/body-composition',json={'height':175,'weight':75,'body_fat_rate':20,'muscle_mass':32,'age':24,'sex':'male','measured_date':'2026-10-01'},headers=prepared).status_code==201
    old=client.post('/api/exercise-logs',json={'template_id':6000,'duration':20,'sets':2,'reps':10,'weight':40,'exercise_date':'2026-10-06'},headers=prepared)
    assert old.status_code==201
    saved=client.post('/api/exercise-logs',json={'template_id':6000,'duration':20,'sets':3,'reps':10,'weight':40,'exercise_date':'2026-10-13'},headers=prepared)
    assert saved.status_code==201
    balance=client.get(path,headers=prepared).json['exercise']['muscle_balance']
    group=next(g for g in balance['groups'] if g['sets'])
    assert group['sets']==3 and group['previous_sets']==2 and group['volume_kg']==1200
    eid=saved.json['exercise_id']
    assert client.patch(f'/api/exercise-logs/{eid}',json={'sets':4},headers=prepared).status_code==200
    assert client.get(path,headers=prepared).json['exercise']['muscle_balance']['total_sets']==4
    assert client.delete(f'/api/exercise-logs/{eid}',headers=prepared).status_code==204
    assert client.get(path,headers=prepared).json['exercise']['muscle_balance']['total_sets']==0
    assert client.get(path).status_code==401
    client.post('/api/auth/register',json={'name':'다른 사용자','email':'other@example.test','password':'Password123!'})
    token=client.post('/api/auth/login',json={'email':'other@example.test','password':'Password123!'}).json['access_token']
    other=client.get(path,headers={'Authorization':'Bearer '+token}).json['exercise']['muscle_balance']
    assert other['total_sets']==0 and all(g['previous_sets']==0 for g in other['groups'])
