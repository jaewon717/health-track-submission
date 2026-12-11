from datetime import date, timedelta


def scenario(reference=date(2026,10,13)):
    today=reference.isoformat()
    before=(reference-timedelta(days=6)).isoformat()
    start=(reference-timedelta(days=12)).isoformat()
    end=(reference+timedelta(days=60)).isoformat()
    return [
        (1,'회원가입','POST','/api/auth/register',{'email':'demo@example.com','password':'ExampleOnly123!','name':'검증 사용자'},201),
        (2,'로그인','POST','/api/auth/login',{'email':'demo@example.com','password':'ExampleOnly123!'},200),
        (4,'프로필 조회','GET','/api/users/profile',None,200),
        (5,'목표 설정','POST','/api/goals',{'goal_type':'diet','target_weight':68,'start_date':start,'end_date':end,'weekly_exercise_target':4},201),
        (7,'이전 체성분 등록','POST','/api/body-composition',{'height':175,'weight':75,'body_fat_rate':20,'muscle_mass':32,'age':24,'sex':'male','measured_date':before},201),
        (7,'현재 체성분 등록','POST','/api/body-composition',{'height':175,'weight':74,'body_fat_rate':19,'muscle_mass':32.5,'age':24,'sex':'male','measured_date':today},201),
        (6,'활동량 설정','POST','/api/activity',{'activity_level':'moderate'},201),
        (8,'체성분 조회','GET','/api/body-composition?limit=6',None,200),
        (9,'권장 칼로리','GET','/api/nutrition/recommended-calories',None,200),
        (10,'영양소 목표','GET','/api/nutrition/nutrient-goals',None,200),
        (11,'음식 선호 저장','POST','/api/food-preferences',{'preferences':[{'food_id':102,'pref_type':'P'},{'food_id':106,'pref_type':'R'},{'food_id':104,'pref_type':'A'}]},200),
        (12,'식단 추천','POST','/api/meal-recommendations/generate',{'date':today},200),
        (13,'식단 기록','POST','/api/meal-logs',{'meal_date':today,'meal_type':'lunch','food_id':102,'amount':200},201),
        (14,'식단 조회','GET','/api/meal-logs?date='+today,None,200),
        (15,'운동 추천','GET','/api/exercise-recommendations',None,200),
        (16,'운동 기록','POST','/api/exercise-logs',{'template_id':2,'duration':60,'sets':4,'reps':12,'weight':100,'exercise_date':today},201),
        (17,'운동 조회','GET','/api/exercise-logs?date='+today,None,200),
        (18,'진행도 분석','GET','/api/progress?period=weekly',None,200),
        (19,'대시보드','GET','/api/dashboard/summary',None,200),
        (20,'마이페이지','GET','/api/users/mypage',None,200),
        (3,'로그아웃','POST','/api/auth/logout',None,200),
    ]
