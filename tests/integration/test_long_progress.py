from datetime import date
import pytest


def body(client,auth,day,weight):
    r=client.post('/api/body-composition',headers=auth,json={'height':175,'weight':weight,'body_fat_rate':20,'muscle_mass':32,'age':24,'sex':'male','measured_date':day})
    assert r.status_code==201,r.json
    return r.json

@pytest.mark.parametrize('period,start',[('quarterly','2026-07-14'),('half_year','2026-04-14'),('yearly','2025-10-14')])
def test_long_period_includes_boundary_and_real_body_values(client,prepared,period,start):
    from datetime import timedelta
    body(client,prepared,(date.fromisoformat(start)-timedelta(days=1)).isoformat(),85)
    body(client,prepared,start,80)
    r=client.get('/api/progress?period='+period,headers=prepared)
    assert r.status_code==200,r.json
    assert r.json['period_start']==start
    assert r.json['body_trend'][0]['date']==start
    assert r.json['body_trend'][0]['weight']==80
    assert r.json['body_trend'][-1]['weight']==74
    assert r.json['weight_change']==-6
    assert all(x['date']>=start for x in r.json['body_trend'])

def test_body_changes_and_delete_are_reflected_without_stale_analysis(client,prepared):
    item=body(client,prepared,'2026-08-01',80)
    path='/api/body-composition/'+str(item['body_id'])
    assert client.get('/api/progress?period=quarterly',headers=prepared).json['weight_change']==-6
    assert client.patch(path,headers=prepared,json={'weight':78}).status_code==200
    assert client.get('/api/progress?period=quarterly',headers=prepared).json['weight_change']==-4
    assert client.delete(path,headers=prepared).status_code==204
    result=client.get('/api/progress?period=quarterly',headers=prepared).json
    assert result['weight_change']==-1
    assert '2026-08-01' not in [r['date'] for r in result['body_trend']]

def test_long_period_no_goal_and_single_measurement(client,auth):
    body(client,auth,'2026-10-13',74)
    r=client.get('/api/progress?period=yearly',headers=auth)
    assert r.status_code==200
    assert r.json['recorded_days']==1 and r.json['weight_change'] is None
    body(client,auth,'2026-10-12',75)
    r=client.get('/api/progress?period=yearly',headers=auth)
    assert r.status_code==200 and r.json['weight_change']==-1
    assert r.json['goal_achievement_rate'] is None
