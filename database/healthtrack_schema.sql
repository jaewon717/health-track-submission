-- HealthTrack DB 스키마 (SQLite)
-- 문서번호: HT-DB-001 | 버전: 1.0 | 작성일: 2026-09-30
-- 설계 기준: 1학기 ERD.png
-- 적용 대상: 테이블이 없는 신규 데이터베이스
-- 테이블 및 컬럼 명칭은 원본 ERD를 유지합니다.
-- 상세 변환 기준과 참조 관계는 docs/DB_스키마_설명서.md에 기술합니다.

PRAGMA foreign_keys = ON;

BEGIN;

-- 01. User: 사용자 기본 정보
CREATE TABLE "User" (
    "user_id" INTEGER PRIMARY KEY,
    "email" VARCHAR(100) UNIQUE,
    "password_hash" VARCHAR(255),
    "name" VARCHAR(50),
    "created_at" DATETIME
);

-- 02. Food: 음식 분류 및 100g 기준 영양 정보
CREATE TABLE "Food" (
    "food_id" INTEGER PRIMARY KEY,
    "category" VARCHAR(50),
    "calories_per_100g" FLOAT,
    "carb_per_100g" FLOAT,
    "protein_per_100g" FLOAT,
    "fat_per_100g" FLOAT
);

-- 03. ExerciseTemplate: 운동 추천 기준 정보
CREATE TABLE "ExerciseTemplate" (
    "template_id" INTEGER PRIMARY KEY,
    "exercise_type" VARCHAR(20),
    "exercise_name" VARCHAR(100),
    "target_muscle" VARCHAR(100),
    "goal_type" VARCHAR(20),
    "met_value" FLOAT
);

-- 04. Goal: 사용자 목표
CREATE TABLE "Goal" (
    "goal_id" INTEGER PRIMARY KEY,
    "user_id" INT REFERENCES "User"(user_id),
    "goal_type" VARCHAR(20),
    "target_weight" FLOAT,
    "start_date" DATE,
    "end_date" DATE
);

-- 05. Activity: 사용자 활동량 및 에너지 소비량
CREATE TABLE "Activity" (
    "activity_id" INTEGER PRIMARY KEY,
    "user_id" INT REFERENCES "User"(user_id),
    "activity_level" VARCHAR(20),
    "activity_factor" FLOAT,
    "bmr" FLOAT,
    "tdee" FLOAT
);

-- 06. BodyComposition: 체성분 측정 기록
CREATE TABLE "BodyComposition" (
    "body_id" INTEGER PRIMARY KEY,
    "user_id" INT REFERENCES "User"(user_id),
    "height" FLOAT,
    "weight" FLOAT,
    "body_fat_rate" FLOAT,
    "muscle_mass" FLOAT,
    "bmi" FLOAT,
    "fat_mass" FLOAT,
    "lean_mass" FLOAT,
    "measured_date" DATE
);

-- 07. FoodPreference: 사용자 음식 선호·제한·알레르기 정보
CREATE TABLE "FoodPreference" (
    "preference_id" INTEGER PRIMARY KEY,
    "user_id" INT REFERENCES "User"(user_id),
    "preferred_food_id" INT REFERENCES "Food"(food_id),
    "restricted_food_id" INT REFERENCES "Food"(food_id),
    "allergy_food_id" INT REFERENCES "Food"(food_id)
);

-- 08. UserFoodPreference: 사용자와 음식의 선호 관계
CREATE TABLE "UserFoodPreference" (
    "user_id" INT NOT NULL REFERENCES "User"(user_id),
    "food_id" INT NOT NULL REFERENCES "Food"(food_id),
    "pref_type" VARCHAR(10),
    "created_at" DATETIME,
    PRIMARY KEY (user_id, food_id)
);

-- 09. MealRecommendation: 식단 추천 결과
CREATE TABLE "MealRecommendation" (
    "recommendation_id" INTEGER PRIMARY KEY,
    "user_id" INT REFERENCES "User"(user_id),
    "meal_type" VARCHAR(10),
    "recommended_at" DATETIME,
    "total_calories" FLOAT,
    "total_carbs" FLOAT,
    "total_protein" FLOAT,
    "total_fat" FLOAT
);

-- 10. MealLog: 식단 섭취 기록
CREATE TABLE "MealLog" (
    "meal_log_id" INTEGER PRIMARY KEY,
    "user_id" INT REFERENCES "User"(user_id),
    "meal_date" DATE,
    "meal_type" VARCHAR(10),
    "food_id" INT REFERENCES "Food"(food_id),
    "amount" FLOAT,
    "calories" FLOAT
);

-- 11. ExerciseLog: 운동 수행 기록
CREATE TABLE "ExerciseLog" (
    "exercise_id" INTEGER PRIMARY KEY,
    "user_id" INT REFERENCES "User"(user_id),
    "template_id" INT REFERENCES "ExerciseTemplate"(template_id),
    "duration" INT,
    "sets" INT,
    "reps" INT,
    "weight" FLOAT,
    "calories_burned" FLOAT,
    "exercies_date" DATE
);

-- 12. ProgressAnalysis: 신체 변화 및 목표 달성 분석
CREATE TABLE "ProgressAnalysis" (
    "progress_id" INTEGER PRIMARY KEY,
    "user_id" INT REFERENCES "User"(user_id),
    "weight_change" FLOAT,
    "body_fat_change" FLOAT,
    "muscle_change" FLOAT,
    "goal_achievement_rate" FLOAT,
    "exercise_count" INT,
    "analysis_date" DATE
);

COMMIT;
