from itertools import combinations
from datetime import timedelta
from .validation import require

FACTORS = {'sedentary': 1.2, 'light': 1.375, 'moderate': 1.55, 'active': 1.725, 'very_active': 1.9}
ADJUSTMENTS = {'diet': -400, 'maintain': 0, 'bulk': 400, 'lean_mass': 200}
MEALS = {'breakfast': .25, 'lunch': .35, 'dinner': .30, 'snack': .10}
STRATEGIES = {'diet': ('유산소 60% / 웨이트 40%', .6), 'bulk': ('웨이트 80% / 유산소 20%', .2), 'maintain': ('유산소 50% / 웨이트 50%', .5), 'lean_mass': ('웨이트 70% / 유산소 30%', .3)}

def composition(height, weight, fat_rate):
    fat = weight * fat_rate / 100
    return {'bmi': round(weight / (height / 100) ** 2, 2), 'fat_mass': round(fat, 2), 'lean_mass': round(weight - fat, 2)}

def nutrients(calories, weight, protein_factor=1.6, fat_ratio=.2):
    protein = weight * protein_factor
    fat_kcal = calories * fat_ratio
    carb_kcal = calories - protein * 4 - fat_kcal
    require(calories > 0 and carb_kcal >= 0, '입력된 BMR·체중·목표로 영양소 목표를 계산할 수 없습니다.')
    return {'target_calories': round(calories, 2), 'protein_g': round(protein, 2), 'protein_kcal': round(protein*4, 2), 'fat_g': round(fat_kcal/9, 2), 'fat_kcal': round(fat_kcal, 2), 'carb_g': round(carb_kcal/4, 2), 'carb_kcal': round(carb_kcal, 2)}

def achievement(initial, current, target):
    if initial is None or current is None or target is None or initial == target:
        return None
    return round(max(0, min(100, (current-initial)/(target-initial)*100)), 2)

def streak(dates, today):
    dates = set(dates)
    cursor = today if today in dates else today - timedelta(days=1)
    count = 0
    while cursor in dates:
        count += 1
        cursor -= timedelta(days=1)
    return count

def recommend(foods, preferences, target, recent_uses=None, recent_meals=None):
    from .meal_planner import plan
    return plan(foods, preferences, target, recent_uses, recent_meals)


def harris_benedict(weight, height, age, sex):
    require(sex in ('male', 'female') and 18 <= age <= 100, '성인 나이와 계산용 성별이 필요합니다.')
    require(weight > 0 and height > 0, '키와 체중은 양수여야 합니다.')
    if sex == 'male':
        value = 88.362 + 13.397 * weight + 4.799 * height - 5.677 * age
    else:
        value = 447.593 + 9.247 * weight + 3.098 * height - 4.330 * age
    require(value > 0, 'BMR을 계산할 수 없습니다.')
    return round(value, 2)


def energy_expenditure(weight, height, age, sex, activity_level):
    bmr = harris_benedict(weight, height, age, sex)
    return {'bmr': bmr, 'tdee': round(bmr * FACTORS[activity_level], 2), 'activity_factor': FACTORS[activity_level], 'bmr_formula': 'revised_harris_benedict_1984'}


def exercise_calories(met, body_weight, duration):
    require(met > 0 and body_weight > 0 and duration > 0, 'MET·체중·시간은 양수여야 합니다.')
    return round(met * body_weight * duration / 60, 2)


def cheat_day_guidance(tdee, intake, distinct_days, selected_day_is_cheat=False):
    warnings = []
    if distinct_days > 1 or (distinct_days >= 1 and not selected_day_is_cheat):
        warnings.append({'code': 'CHEAT_DAY_FREQUENCY', 'message': '최근 7일의 치트데이 기록을 확인해 주세요. 주 1회 이하를 기준으로 안내합니다.'})
    if intake > tdee * 1.20:
        warnings.append({'code': 'OVER_120_PERCENT', 'message': '기록된 섭취량이 TDEE의 120%를 초과했습니다.'})
    elif intake > tdee * 1.15:
        warnings.append({'code': 'OVER_ALLOWED_RANGE', 'message': '기록된 섭취량이 치트데이 안내 상한을 초과했습니다.'})
    return {'cheat_days_last_7days': distinct_days, 'recommended_max_days': 1, 'allowed_calories_min': round(tdee, 2), 'allowed_calories_max': round(tdee * 1.15, 2), 'warning_threshold': round(tdee * 1.20, 2), 'calories_intake': round(intake, 2), 'warnings': warnings}


def cheat_day_food_options(foods, remaining_calories, excluded_ids=(), limit=3):
    if remaining_calories < 40:
        return []
    excluded = set(excluded_ids)
    categories = (
        ('샐러드·채소', ('샐러드', '채소', '나물')),
        ('단백질 메뉴', ('닭가슴살', '닭', '두부', '생선', '계란', '달걀')),
        ('가벼운 식사', ('죽', '국', '수프')),
    )
    candidates = [f for f in foods if f['food_id'] not in excluded
                  and f.get('food_name') and f.get('calories_per_100g') is not None
                  and 40 <= f['calories_per_100g'] <= min(350, remaining_calories)
                  and f.get('protein_per_100g') is not None and f['protein_per_100g'] >= 0]
    def score(food):
        return (-food['protein_per_100g'] / max(food['calories_per_100g'], 1),
                food['calories_per_100g'], food['food_id'])
    selected = []
    for label, words in categories:
        matches = [f for f in candidates if f['food_id'] not in {x['food_id'] for x in selected}
                   and any(word in f['food_name'] for word in words)]
        if matches:
            chosen = min(matches, key=score)
            selected.append({**chosen, 'group': label})
    for food in sorted(candidates, key=score):
        if len(selected) >= limit:
            break
        if food['food_id'] not in {x['food_id'] for x in selected}:
            selected.append({**food, 'group': '기타 선택지'})
    return [{'food_id': f['food_id'], 'food_name': f['food_name'],
             'group': f['group'], 'suggested_amount_g': 100,
             'calories': round(f['calories_per_100g'], 2),
             'protein_g': round(f['protein_per_100g'], 2)} for f in selected[:limit]]


def weekly_routine(templates, goal_type, start, days=3, session_minutes=60):
    require(1 <= days <= 7, '주간 운동일은 1~7일이어야 합니다.')
    cardio = [t for t in templates if t['exercise_type'] == 'cardio']
    strength = [t for t in templates if t['exercise_type'] == 'weight']
    require(cardio and strength, '유산소와 근력 운동 템플릿이 모두 필요합니다.', 409)
    ratio = STRATEGIES[goal_type][1]
    cardio_minutes = round(session_minutes * ratio)
    strength_minutes = session_minutes - cardio_minutes
    count_sets, reps = {'diet': (2, 12), 'maintain': (2, 12), 'bulk': (3, 10), 'lean_mass': (3, 10)}[goal_type]
    offsets = {1:[0],2: [0, 3], 3: [0, 2, 4], 4: [0, 2, 4, 6], 5: [0, 1, 3, 4, 6],6:list(range(6)),7:list(range(7))}[days]
    schedule = []
    for index, offset in enumerate(offsets):
        c = cardio[index % len(cardio)]
        s = strength[index % len(strength)]
        schedule.append({'date': start + timedelta(days=offset), 'duration_min': session_minutes, 'exercises': [
            {'template_id': c['template_id'], 'exercise_name': c['exercise_name'], 'exercise_type': 'cardio', 'duration_min': cardio_minutes, 'sets': None, 'reps': None},
            {'template_id': s['template_id'], 'exercise_name': s['exercise_name'], 'exercise_type': 'weight', 'duration_min': strength_minutes, 'sets': count_sets, 'reps': reps},
        ]})
    return {'goal_type': goal_type, 'training_days': days, 'total_duration_min': days * session_minutes, 'cardio_ratio': ratio, 'strength_ratio': round(1-ratio, 2), 'schedule': schedule, 'policy': 'healthtrack_general_routine_v1', 'guidance': '목표별 일반 예시 루틴입니다. 세트 간 휴식과 준비 시간을 포함하며 개인의 체력·질환·부상에 맞춘 처방은 아닙니다.'}


def quantitative_feedback(totals, targets, exercise_count, exercise_target):
    messages = []
    for key, label, unit in [('protein', '단백질', 'g'), ('carbs', '탄수화물', 'g'), ('fat', '지방', 'g'), ('calories', '열량', 'kcal')]:
        target = targets.get(key)
        if target is None:
            continue
        delta = round(totals[key] - target, 2)
        direction = '부족합니다' if delta < 0 else '초과합니다' if delta > 0 else '일치합니다'
        messages.append({'metric': key, 'actual': round(totals[key], 2), 'target': round(target, 2), 'difference': delta, 'unit': unit, 'message': f'기록된 {label}은(는) 기간 목표 대비 {abs(delta):g}{unit} {direction}.'})
    if exercise_target is not None:
        messages.append({'metric': 'exercise_count', 'actual': exercise_count, 'target': exercise_target, 'difference': exercise_count-exercise_target, 'unit': '회', 'message': f'운동은 주간 목표 {exercise_target}회 중 {exercise_count}회 기록했습니다.'})
    return messages
