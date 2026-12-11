-- HealthTrack: original ERD transcription draft, not approved production schema.

-- Foreign-key targets for food references are inferred from column names.

-- No DROP, no automatic migrations. Run only against a NEW database.

PRAGMA foreign_keys = ON;

BEGIN;

CREATE TABLE "User" (
    "user_id" INTEGER PRIMARY KEY,
    "email" VARCHAR(100) UNIQUE,
    "password_hash" VARCHAR(255),
    "name" VARCHAR(50),
    "created_at" DATETIME
);

CREATE TABLE "Food" (
    "food_id" INTEGER PRIMARY KEY,
    "category" VARCHAR(50),
    "calories_per_100g" FLOAT,
    "carb_per_100g" FLOAT,
    "protein_per_100g" FLOAT,
    "fat_per_100g" FLOAT
);

CREATE TABLE "ExerciseTemplate" (
    "template_id" INTEGER PRIMARY KEY,
    "exercise_type" VARCHAR(20),
    "exercise_name" VARCHAR(100),
    "target_muscle" VARCHAR(100),
    "goal_type" VARCHAR(20),
    "met_value" FLOAT
);

CREATE TABLE "Goal" (
    "goal_id" INTEGER PRIMARY KEY,
    "user_id" INT REFERENCES "User"(user_id),
    "goal_type" VARCHAR(20),
    "target_weight" FLOAT,
    "start_date" DATE,
    "end_date" DATE
);

CREATE TABLE "Activity" (
    "activity_id" INTEGER PRIMARY KEY,
    "user_id" INT REFERENCES "User"(user_id),
    "activity_level" VARCHAR(20),
    "activity_factor" FLOAT,
    "bmr" FLOAT,
    "tdee" FLOAT
);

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

CREATE TABLE "FoodPreference" (
    "preference_id" INTEGER PRIMARY KEY,
    "user_id" INT REFERENCES "User"(user_id),
    "preferred_food_id" INT REFERENCES "Food"(food_id),
    "restricted_food_id" INT REFERENCES "Food"(food_id),
    "allergy_food_id" INT REFERENCES "Food"(food_id)
);

CREATE TABLE "UserFoodPreference" (
    "user_id" INT NOT NULL REFERENCES "User"(user_id),
    "food_id" INT NOT NULL REFERENCES "Food"(food_id),
    "pref_type" VARCHAR(10),
    "created_at" DATETIME,
    PRIMARY KEY (user_id, food_id)
);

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

CREATE TABLE "MealLog" (
    "meal_log_id" INTEGER PRIMARY KEY,
    "user_id" INT REFERENCES "User"(user_id),
    "meal_date" DATE,
    "meal_type" VARCHAR(10),
    "food_id" INT REFERENCES "Food"(food_id),
    "amount" FLOAT,
    "calories" FLOAT
);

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
