from backend.logic import energy_expenditure, harris_benedict


def test_revised_harris_benedict_male_reference():
    # 88.362 + 13.397×70 + 4.799×175 - 5.677×25 = 1724.052 kcal
    assert harris_benedict(70, 175, 25, 'male') == 1724.05


def test_tdee_uses_rounded_bmr_and_moderate_activity_factor():
    # 앱 규칙: 반올림한 BMR 1724.05 × 활동계수 1.55 = 2672.2775 kcal
    result = energy_expenditure(70, 175, 25, 'male', 'moderate')
    assert result['bmr'] == 1724.05
    assert result['activity_factor'] == 1.55
    assert result['tdee'] == 2672.28
