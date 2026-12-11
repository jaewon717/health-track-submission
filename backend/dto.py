from datetime import timedelta
from .validation import require, number, choice, date_value
from .logic import composition, MEALS


def record_date(value, field, today):
    day = date_value(value, field)
    require(today - timedelta(days=3650) <= day <= today, f'{field}: 오늘부터 과거 10년(3650일) 이내의 기록만 허용합니다.')
    return day


def boolean(data, field, default=False):
    value = data.get(field, default)
    require(type(value) is bool, f'{field}: true 또는 false가 필요합니다.')
    return value


def body_values(data, today):
    height, weight = number(data, 'height', 50, 300), number(data, 'weight', 20, 500)
    fat = number(data, 'body_fat_rate', 0, 100)
    muscle = number(data, 'muscle_mass', 0, weight)
    return dict(height=height, weight=weight, body_fat_rate=fat, muscle_mass=muscle,
                age=number(data, 'age', 18, 100, integer=True), sex=choice(data, 'sex', ('male', 'female')),
                measured_date=record_date(data.get('measured_date'), 'measured_date', today), **composition(height, weight, fat))


def meal_values(data, today):
    return dict(food_id=number(data, 'food_id', 1, 2147483647, integer=True), amount=number(data, 'amount', .1, 10000),
                meal_type=choice(data, 'meal_type', MEALS), meal_date=record_date(data.get('meal_date'), 'meal_date', today),
                is_cheat_day=boolean(data, 'is_cheat_day'))


def exercise_values(data, today):
    return dict(template_id=number(data, 'template_id', 1, 2147483647, integer=True), duration=number(data, 'duration', .1, 1440),
                sets=number(data, 'sets', 1, 1000, optional=True, integer=True), reps=number(data, 'reps', 1, 10000, optional=True, integer=True),
                weight=number(data, 'weight', 0, 1000, optional=True), distance=number(data, 'distance', 0, 1000, optional=True),
                heart_rate=number(data, 'heart_rate', 30, 250, optional=True, integer=True),
                planned_sets=number(data, 'planned_sets', 1, 1000, optional=True, integer=True),
                rir=number(data, 'rir', 0, 10, optional=True, integer=True), pain=boolean(data, 'pain'),
                exercies_date=record_date(data.get('exercise_date'), 'exercise_date', today))


def patch_data(data, existing, allowed):
    require(bool(data), '수정할 항목이 필요합니다.')
    require(not set(data).difference(allowed), '수정할 수 없는 필드가 포함되어 있습니다.')
    return {**existing, **data}
