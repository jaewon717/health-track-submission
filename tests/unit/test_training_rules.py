from datetime import date,timedelta
import pytest
from backend.training import progression,evidence_routine,exercise_metrics
from scripts.build_domestic import parse_food,exercise_catalog
TODAY=date(2026,10,13)

def logs(**updates):
    return [dict(exercise_id=i+1,exercise_date=TODAY-timedelta(days=i*3),weight=40,sets=3,reps=13,rir=2,pain=False,**{})|updates for i in range(2)]

def test_progression_upper_lower():
    assert progression(logs(),TODAY)['recommended_weight_kg']==41
    assert progression(logs(),TODAY,lower_body=True)['recommended_weight_kg']==42

@pytest.mark.parametrize('update,action',[({'pain':True},'stop_and_review'),({'rir':None},'record_effort'),({'rir':0},'reduce_or_hold'),({'reps':7},'reduce_or_hold'),({'reps':12},'increase_repetitions'),({'sets':1},'increase_repetitions'),({'weight':None},'increase_repetitions')])
def test_progression_holds(update,action):assert progression(logs(**update),TODAY)['action']==action

def test_same_day_not_two_sessions():
    assert progression(logs(exercise_date=TODAY),TODAY)['action']=='increase_repetitions'

def test_break_and_first_record():
    assert progression(logs(),TODAY+timedelta(days=22))['action']=='reassess_after_break'
    assert progression([],TODAY)['recommended_weight_kg'] is None

def test_different_weight_not_progression():
    rows=logs();rows[1]['weight']=30
    assert progression(rows,TODAY)['action']=='increase_repetitions'

@pytest.mark.parametrize('goal',['diet','bulk','maintain','lean_mass'])
@pytest.mark.parametrize('days',[2,3,4,5])
def test_routine_budget_and_rest(goal,days):
    templates=[t for t in exercise_catalog() if t['goal_type']==goal]+[dict(template_id=1,exercise_type='cardio',exercise_name='걷기',met_value=3.8)]
    plan=evidence_routine(templates,goal,TODAY,TODAY,days,60)
    assert len(plan['schedule'])==days
    for session in plan['schedule']:
        assert session['warmup_recovery_min']+sum(e['duration_min'] for e in session['exercises'])==60
        assert session['warmup_recovery_min']>=5
    for a,b in zip(plan['schedule'],plan['schedule'][1:]):
        if (b['date']-a['date']).days==1:assert a['split']!=b['split']

@pytest.mark.parametrize('minutes',[20,30,120])
def test_home_equipment_time(minutes):
    templates=exercise_catalog()+[dict(template_id=1,exercise_type='cardio',exercise_name='걷기',met_value=3.8)]
    result=evidence_routine(templates,'bulk',TODAY,TODAY,3,minutes,equipment='home')
    ids={t['template_id']:t for t in templates}
    assert all(ids[e['template_id']].get('equipment') in ('bodyweight','dumbbell') for d in result['schedule'] for e in d['exercises'] if e['exercise_type']=='weight')

@pytest.mark.parametrize('basis,energy,reason',[('100ml','100','unsupported_basis'),('100g','','missing_nutrients'),('100g','NaN','invalid_nutrients'),('100g','1200','invalid_nutrients')])
def test_food_rejects_bad_basis_and_missing(basis,energy,reason):
    row=dict(NUT_CON_SRTR_QUA=basis,ENERC=energy,CHOCDF='20',PROT='3',FATCE='1',FOOD_CD='a',FOOD_NM='밥')
    assert parse_food(row)[1]==reason

def test_food_provenance_brand_and_serving():
    row=dict(NUT_CON_SRTR_QUA='100g',ENERC='100',CHOCDF='20',PROT='3',FATCE='1',FOOD_CD='a',FOOD_NM='밥',MKR_NM='제조사',FOOD_SIZE='210g')
    f,_=parse_food(row)
    assert f['brand']=='제조사' and f['serving_g']==210 and f['market']=='KR'
    assert parse_food(row)[0]['food_id']==f['food_id']

def test_metrics():
    assert exercise_metrics(dict(exercise_type='weight',weight=40,sets=3,reps=10))['volume_kg']==1200
    m=exercise_metrics(dict(exercise_type='cardio',distance=3,duration=30,heart_rate=140),30)
    assert m['average_speed_kmh']==6 and m['heart_rate_intensity']=='moderate'
    assert exercise_metrics(dict(exercise_type='cardio',heart_rate=140))['heart_rate_intensity'] is None

def test_pain_blocks_scheduled_sets():
    templates=[t for t in exercise_catalog() if t['goal_type']=='bulk']+[dict(template_id=1,exercise_type='cardio',exercise_name='걷기',met_value=3.8)]
    records=[r|{'exercise_key':'bench_press'} for r in logs(pain=True)]
    plan=evidence_routine(templates,'bulk',TODAY,TODAY,2,120,history=records)
    bench=next(e for d in plan['schedule'] for e in d['exercises'] if e.get('exercise_key')=='bench_press')
    assert bench['status']=='paused_pain' and bench['sets']==0 and bench['duration_min']==0
