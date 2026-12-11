from datetime import date
from backend.exercise_progress import exercise_progress

def record(day,weight,sets=3,reps=10,key='bench',ident=1):
    return dict(exercise_id=ident,template_id=1,exercise_type='weight',exercise_key=key,exercise_name=key,target_muscle='가슴',exercise_date=date(2026,11,day),weight=weight,sets=sets,reps=reps,rir=None,pain=False)

def test_compare_distinct_days_and_aggregate_sets():
    r=exercise_progress([record(10,40),record(17,45),record(17,40,2,12,ident=2)],date(2026,11,17))[0]
    assert r['change']['weight']==5 and r['latest']['sets']==5
    assert r['latest']['volume']==2310 and r['change']['volume']==1110
    assert len(r['history'])==2 and r['new_best']

def test_lower_load_higher_volume_and_separate_exercises():
    rows=[record(10,40,reps=8),record(17,35,reps=15),record(17,100,key='squat')]
    r=next(r for r in exercise_progress(rows,date(2026,11,17)) if r['exercise_key']=='bench')
    assert r['change']['weight']==-5 and r['change']['volume']==615
    assert not r['new_best']

def test_missing_weight_single_session_and_future_excluded():
    r=exercise_progress([record(17,None),record(18,100)],date(2026,11,17))[0]
    assert r['previous'] is None and r['latest']['volume'] is None
    assert r['change']['weight'] is None and not r['new_best']
