from datetime import date

import pytest

from backend.dto import body_values
from backend.validation import APIError


VALID_BODY = {
    'height': 175,
    'weight': 75,
    'body_fat_rate': 20,
    'muscle_mass': 32,
    'age': 24,
    'sex': 'male',
    'measured_date': '2026-10-13',
}


@pytest.mark.parametrize('field,bad_value', [
    ('height', -100), ('height', 0), ('height', 3000), ('height', 'abc'),
    ('weight', -100), ('weight', 0), ('weight', 3000), ('weight', 'abc'),
])
def test_body_values_reject_invalid_height_or_weight(field, bad_value):
    # DTO 검증을 DB·HTTP 없이 실행하여 잘못된 값의 처리 규칙만 확인합니다.
    with pytest.raises(APIError, match=field):
        body_values({**VALID_BODY, field: bad_value}, date(2026, 10, 13))
