from backend.volume_feedback import volume_feedback


def row(**kw):
    return dict(exercise_type='weight',target_muscle='가슴',sets=3,reps=10,weight=40,exercise_date='2026-11-17',exercise_name='벤치프레스',exercise_key='bench',**kw)

def template():
    return dict(template_id=1,exercise_key='bench',exercise_name='벤치프레스',exercise_type='weight',target_muscle='가슴',equipment='barbell')

def test_sets_volume_and_previous_period():
    r=volume_feedback([row()],[],{'days':3},{'goal_type':'bulk'},None,[template()])
    chest=r['groups'][0]
    assert chest['sets']==3 and chest['volume_kg']==1200
    assert chest['remaining_sets']==3 and chest['sets_change']==3
    assert chest['suggestions'][0]['suggested_sets']==2


def test_pain_blocks_suggestions_without_hiding_records():
    r=volume_feedback([row(pain=True)],[],{}, {'goal_type':'bulk'},None,[template()])
    assert r['total_sets']==3 and r['recommendations_paused']
    assert all(not x['suggestions'] for x in r['groups'])


def test_equipment_and_no_goal():
    r=volume_feedback([],[],{'equipment':'bodyweight'}, {'goal_type':'bulk'},None,[template()])
    assert all(not x['suggestions'] for x in r['groups'])
    r=volume_feedback([],[],{},None,None,[template()])
    assert all(x['reference_sets'] is None and not x['suggestions'] for x in r['groups'])


def test_bodyweight_and_cardio_not_inflated():
    x=row();x['weight']=None
    y=row();y['exercise_type']='cardio'
    r=volume_feedback([x,y],[x],{}, {'goal_type':'bulk'},None,[])
    assert r['total_sets']==3
    assert r['groups'][0]['volume_kg']==0 and r['groups'][0]['sets_change']==0
