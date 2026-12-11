from datetime import date
import pytest
from backend.logic import composition,nutrients,achievement,streak,recommend,FACTORS
from backend.validation import APIError,number,date_value

def test_composition():
    assert composition(175,75,20)=={'bmi':24.49,'fat_mass':15,'lean_mass':60}
def test_nutrient_energy_balance():
    result=nutrients(2157.5,72.5)
    assert result['protein_g']==116
    assert result['protein_kcal']+result['fat_kcal']+result['carb_kcal']==2157.5
    assert result['fat_kcal']==431.5
def test_insufficient_calories_rejected():
    with pytest.raises(APIError): nutrients(100,100)
@pytest.mark.parametrize('initial,current,target,expected',[(75,72,69,50),(75,80,69,0),(75,60,69,100),(60,63,66,50),(70,70,70,None),(None,70,60,None)])
def test_goal_achievement(initial,current,target,expected):
    assert achievement(initial,current,target)==expected
@pytest.mark.parametrize('days,expected',[([13,12,11],3),([12,11],2),([11,10],0),([],0),([13,13,11],1)])
def test_streak(days,expected):
    assert streak([date(2026,10,d) for d in days],date(2026,10,13))==expected
@pytest.mark.parametrize('value',[True,False,'20',None,float('nan'),float('inf'),-1])
def test_number_rejects_invalid(value):
    with pytest.raises(APIError): number({'x':value},'x')
@pytest.mark.parametrize('value',['2026-02-30','2026-1-01','01-01-2026',None])
def test_date_invalid(value):
    with pytest.raises(APIError): date_value(value)
def test_no_eligible_food():
    with pytest.raises(APIError) as error: recommend([],{},nutrients(2000,70))
    assert error.value.status==404
@pytest.mark.parametrize('level,expected',[('sedentary',1980),('light',2268.75),('moderate',2557.5),('active',2846.25),('very_active',3135)])
def test_activity_factors(level,expected):
    assert 1650*FACTORS[level]==pytest.approx(expected)
