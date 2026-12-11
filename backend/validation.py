import math
import re
from datetime import date

class APIError(Exception):
    def __init__(self, message, status=400):
        self.message, self.status = message, status

def require(condition, message, status=400):
    if not condition:
        raise APIError(message, status)

def number(data, key, low=0, high=100000, optional=False, integer=False):
    value = data.get(key)
    if value is None and optional:
        return None
    require(type(value) in (int, float) and math.isfinite(value), f'{key}: 유한한 숫자가 필요합니다.')
    require(low <= value <= high, f'{key}: {low}~{high} 범위여야 합니다.')
    if integer:
        require(float(value).is_integer(), f'{key}: 정수가 필요합니다.')
        return int(value)
    return float(value)

def choice(data, key, values):
    value = data.get(key)
    require(isinstance(value, str) and value in values, f'{key}: 허용된 값을 입력해 주세요.')
    return value

def date_value(value, field='date'):
    require(isinstance(value, str) and bool(re.fullmatch(r'\d{4}-\d{2}-\d{2}', value)), f'{field}: YYYY-MM-DD 형식이 필요합니다.')
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise APIError(f'{field}: 유효한 날짜가 아닙니다.')

def string(data, key, maximum, minimum=1):
    value = data.get(key)
    require(isinstance(value, str) and minimum <= len(value.strip()) <= maximum, f'{key}: {minimum}~{maximum}자 문자열이 필요합니다.')
    return value.strip()

def email_value(data):
    email = string(data, 'email', 100).lower()
    require(bool(re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', email)), '이메일 형식이 올바르지 않습니다.')
    return email
