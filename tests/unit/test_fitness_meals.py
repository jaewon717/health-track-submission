import json
from pathlib import Path
from collections import Counter
import pytest
from backend.logic import recommend, nutrients
from backend.meal_planner import CATALOG, PORTIONS
from backend.validation import APIError

ROOT = Path(__file__).resolve().parents[2]

def catalog():
    ids = {i for values in CATALOG.values() for i in values}
    foods = json.loads((ROOT/'database/domestic_catalog.json').read_text())['foods']
    foods += json.loads((ROOT/'database/fitness_supplement.json').read_text())['foods']
    return [f for f in foods if f['food_id'] in ids]

@pytest.mark.parametrize('calories,weight', [(1800,60),(2400,78),(2900,85)])
def test_realistic_combinations_and_actual_nutrients(calories,weight):
    foods=catalog(); by_id={f['food_id']:f for f in foods}
    result=recommend(foods,{},nutrients(calories,weight))
    assert set(result)=={'breakfast','lunch','dinner','snack'}
    assert 2 <= len(result['snack']['items']) <= 3
    for key,meal in result.items():
        roles={i['role'] for i in meal['items']}
        if key in ('lunch','dinner'):
            assert 'rice' in roles and 'vegetable' in roles
            assert roles & {'chicken','meat','fish','tofu'}
        for i in meal['items']:
            assert i['amount'] in PORTIONS[i['role']]
            assert not any(w in i['food_name'] for w in ('국밥','잣죽','팥죽'))
        for field, output in [('calories_per_100g','calories'),('carb_per_100g','carbs'),('protein_per_100g','protein'),('fat_per_100g','fat')]:
            assert meal[output] == pytest.approx(sum(by_id[i['food_id']][field]*i['amount']/100 for i in meal['items']),abs=.011)
    assert abs(sum(m['calories'] for m in result.values())-calories)/calories < .15

def test_exclusions_apply_before_selection_and_history_varies_plan():
    foods=catalog(); excluded={i:'A' for i in CATALOG['chicken']}
    excluded.update({i:'R' for i in CATALOG['fruit']})
    first=recommend(foods,excluded,nutrients(2400,78))
    ids=lambda plan:{i['food_id'] for m in plan.values() for i in m['items']}
    assert not ids(first)&excluded.keys()
    second=recommend(foods,excluded,nutrients(2400,78),Counter({i:8 for i in ids(first)}))
    assert ids(first)!=ids(second)

def test_banana_and_shake_are_supported_without_fake_nutrition():
    foods=catalog()
    # Restrict other snack options: still produce a normal banana + water-mixed protein drink.
    excluded={i:'R' for role in ('potato','yogurt') for i in CATALOG[role]}
    result=recommend(foods,excluded,nutrients(2200,75))
    snack=result['snack']['items']
    assert {i['role'] for i in snack}=={'fruit','shake'}
    assert next(i for i in snack if i['role']=='fruit')['amount']==118
    assert '물' in next(i for i in snack if i['role']=='shake')['portion_label']

def test_missing_safe_main_ingredient_does_not_fall_back_to_porridge():
    foods=catalog(); excluded={i:'A' for i in CATALOG['rice']}
    with pytest.raises(APIError) as error: recommend(foods,excluded,nutrients(2200,75))
    assert error.value.status==404


def test_egg_and_dairy_exclusions_still_allow_complete_plan():
    excluded={i:'A' for role in ('egg','yogurt','shake') for i in CATALOG[role]}
    # Fruit + potato remains available without dairy or eggs.
    result=recommend(catalog(),excluded,nutrients(2200,75))
    assert not {i['food_id'] for m in result.values() for i in m['items']} & excluded.keys()


def test_repeated_generation_rotates_main_ingredients_within_nutrition_budget():
    foods=catalog(); history=Counter(); previous={}; signatures=[]
    for _ in range(6):
        result=recommend(foods,{},nutrients(2364,74),history,previous)
        current={k:tuple(i['role'] for i in result[k]['items'] if i['role'] in ('chicken','meat','fish','tofu')) for k in ('lunch','dinner')}
        if signatures:
            assert current['lunch']!=signatures[-1]['lunch']
            assert current['dinner']!=signatures[-1]['dinner']
        signatures.append(current)
        previous={k:m['items'] for k,m in result.items()}
        history.update(i['food_id'] for m in result.values() for i in m['items'])
        assert abs(sum(m['calories'] for m in result.values())-2364)/2364<.15
    assert len({s['lunch'] for s in signatures})>=3


def test_main_protein_and_cuisine_pairing_over_repeated_plans():
    from backend.meal_planner import WESTERN_VEGETABLES, WESTERN_CHICKEN
    history=Counter(); previous={}
    for _ in range(8):
        result=recommend(catalog(),{},nutrients(2400,78),history,previous)
        for meal in ('lunch','dinner'):
            assert {i['role'] for i in result[meal]['items']} & {'chicken','meat','fish'}
        for meal in result.values():
            items=meal['items']; roles={i['role'] for i in items}
            if 'bread' in roles or 'yogurt' in roles:
                assert not roles & {'side','seaweed','tofu','rice','fish','meat'}
                for item in items:
                    if item['role']=='vegetable': assert item['food_id'] in WESTERN_VEGETABLES
                    if item['role']=='chicken': assert item['food_id'] in WESTERN_CHICKEN
        history.update(i['food_id'] for m in result.values() for i in m['items'])
        previous={k:m['items'] for k,m in result.items()}


def test_animal_protein_exclusions_do_not_fall_back_to_tofu_main():
    excluded={i:'A' for r in ('chicken','meat','fish') for i in CATALOG[r]}
    with pytest.raises(APIError):
        recommend(catalog(),excluded,nutrients(2400,78))
