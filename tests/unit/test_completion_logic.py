from datetime import date
import pytest
from backend.logic import harris_benedict,energy_expenditure,exercise_calories,cheat_day_guidance,weekly_routine,quantitative_feedback
from backend.validation import APIError

@pytest.mark.parametrize('sex,weight,height,age,expected',[('male',75,175,24,1796.71),('female',60,165,24,1409.66)])
def test_harris_benedict_reference(sex,weight,height,age,expected):
    assert harris_benedict(weight,height,age,sex)==expected

def test_automatic_tdee():
    assert energy_expenditure(74,175,24,'male','moderate')['tdee']==2764.15

@pytest.mark.parametrize('met,weight,minutes,expected',[(5,74,60,370),(3.8,60,30,114),(7.5,80,20,200)])
def test_met_formula(met,weight,minutes,expected):
    assert exercise_calories(met,weight,minutes)==expected

@pytest.mark.parametrize('intake,code',[(2300,None),(2300.01,'OVER_ALLOWED_RANGE'),(2400,'OVER_ALLOWED_RANGE'),(2400.01,'OVER_120_PERCENT')])
def test_cheat_threshold_boundaries(intake,code):
    result=cheat_day_guidance(2000,intake,0)
    assert result['allowed_calories_min']==2000
    assert result['allowed_calories_max']==2300
    assert [w['code'] for w in result['warnings']]==([code] if code else [])

@pytest.mark.parametrize('days,selected,warn',[(0,False,False),(1,True,False),(1,False,True),(2,True,True)])
def test_cheat_frequency(days,selected,warn):
    assert bool(cheat_day_guidance(2000,1000,days,selected)['warnings'])==warn

@pytest.mark.parametrize('goal,ratio',[('diet',.6),('bulk',.2),('maintain',.5),('lean_mass',.3)])
def test_weekly_routine_minutes(goal,ratio):
    templates=[{'template_id':1,'exercise_name':'걷기','exercise_type':'cardio'},{'template_id':2,'exercise_name':'근력','exercise_type':'weight'}]
    result=weekly_routine(templates,goal,date(2026,10,13),3,60)
    assert len(result['schedule'])==3 and result['total_duration_min']==180
    assert result['cardio_ratio']==ratio
    for day in result['schedule']:
        assert sum(e['duration_min'] for e in day['exercises'])==60
        assert day['exercises'][1]['sets']>0 and day['exercises'][1]['reps']>0

def test_feedback_difference():
    messages=quantitative_feedback({'protein':680,'carbs':1000,'fat':300,'calories':12000},{'protein':700},2,3)
    assert messages[0]['difference']==-20 and '20g 부족' in messages[0]['message']
    assert messages[1]['difference']==-1
