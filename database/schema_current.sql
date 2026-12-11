PRAGMA foreign_keys = ON;
BEGIN IMMEDIATE;
CREATE TABLE "Activity" (
    "activity_id" INTEGER PRIMARY KEY,
    "user_id" INT REFERENCES "User"(user_id),
    "activity_level" VARCHAR(20),
    "activity_factor" FLOAT,
    "bmr" FLOAT,
    "tdee" FLOAT
);

CREATE TABLE BlacklistToken (
    jti VARCHAR(64) PRIMARY KEY NOT NULL,
    expires_at INTEGER NOT NULL,
    user_id INTEGER NOT NULL REFERENCES User(user_id)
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
, age INTEGER CHECK(age IS NULL OR age BETWEEN 18 AND 100), sex VARCHAR(10) CHECK(sex IS NULL OR sex IN ('male','female')));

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
, distance FLOAT CHECK(distance IS NULL OR distance >= 0), heart_rate INTEGER CHECK(heart_rate IS NULL OR heart_rate BETWEEN 30 AND 250), body_weight_kg FLOAT, rir INTEGER CHECK(rir IS NULL OR rir BETWEEN 0 AND 10), pain BOOLEAN NOT NULL DEFAULT 0 CHECK(pain IN (0,1)), planned_sets INTEGER CHECK(planned_sets IS NULL OR planned_sets BETWEEN 1 AND 1000));

CREATE TABLE "ExerciseTemplate" (
    "template_id" INTEGER PRIMARY KEY,
    "exercise_type" VARCHAR(20),
    "exercise_name" VARCHAR(100),
    "target_muscle" VARCHAR(100),
    "goal_type" VARCHAR(20),
    "met_value" FLOAT
, source_id VARCHAR(50), source_url TEXT, is_demo BOOLEAN NOT NULL DEFAULT 0, is_active BOOLEAN NOT NULL DEFAULT 1, exercise_key VARCHAR(80), equipment VARCHAR(20), movement_pattern VARCHAR(20));

CREATE TABLE "Food" (
    "food_id" INTEGER PRIMARY KEY,
    "category" VARCHAR(50),
    "calories_per_100g" FLOAT,
    "carb_per_100g" FLOAT,
    "protein_per_100g" FLOAT,
    "fat_per_100g" FLOAT
, food_name VARCHAR(100), source_id VARCHAR(50), source_url TEXT, original_name TEXT, is_demo BOOLEAN NOT NULL DEFAULT 0, is_active BOOLEAN NOT NULL DEFAULT 1, brand TEXT, market VARCHAR(10), serving_g FLOAT CHECK(serving_g IS NULL OR serving_g > 0), source_date VARCHAR(10));

CREATE TABLE "FoodPreference" (
    "preference_id" INTEGER PRIMARY KEY,
    "user_id" INT REFERENCES "User"(user_id),
    "preferred_food_id" INT REFERENCES "Food"(food_id),
    "restricted_food_id" INT REFERENCES "Food"(food_id),
    "allergy_food_id" INT REFERENCES "Food"(food_id)
);

CREATE TABLE "Goal" (
    "goal_id" INTEGER PRIMARY KEY,
    "user_id" INT REFERENCES "User"(user_id),
    "goal_type" VARCHAR(20),
    "target_weight" FLOAT,
    "start_date" DATE,
    "end_date" DATE
, weekly_exercise_target INTEGER);

CREATE TABLE "MealLog" (
    "meal_log_id" INTEGER PRIMARY KEY,
    "user_id" INT REFERENCES "User"(user_id),
    "meal_date" DATE,
    "meal_type" VARCHAR(10),
    "food_id" INT REFERENCES "Food"(food_id),
    "amount" FLOAT,
    "calories" FLOAT
, is_cheat_day BOOLEAN NOT NULL DEFAULT 0 CHECK(is_cheat_day IN (0,1)));

CREATE TABLE "MealRecommendation" (
    "recommendation_id" INTEGER PRIMARY KEY,
    "user_id" INT REFERENCES "User"(user_id),
    "meal_type" VARCHAR(10),
    "recommended_at" DATETIME,
    "total_calories" FLOAT,
    "total_carbs" FLOAT,
    "total_protein" FLOAT,
    "total_fat" FLOAT
, recommendation_date DATE, items_json TEXT);

CREATE TABLE PasswordReset (
 reset_id INTEGER PRIMARY KEY AUTOINCREMENT,
 user_id INTEGER NOT NULL REFERENCES "User"(user_id) ON DELETE CASCADE,
 token_hash VARCHAR(64) NOT NULL UNIQUE,
 expires_at INTEGER NOT NULL,
 used BOOLEAN NOT NULL DEFAULT 0 CHECK(used IN (0,1))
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
, period_start DATE, period_end DATE);

CREATE TABLE "User" (
    "user_id" INTEGER PRIMARY KEY,
    "email" VARCHAR(100) UNIQUE,
    "password_hash" VARCHAR(255),
    "name" VARCHAR(50),
    "created_at" DATETIME
, auth_version INTEGER NOT NULL DEFAULT 0);

CREATE TABLE "UserFoodPreference" (
    "user_id" INT NOT NULL REFERENCES "User"(user_id),
    "food_id" INT NOT NULL REFERENCES "Food"(food_id),
    "pref_type" VARCHAR(10),
    "created_at" DATETIME,
    PRIMARY KEY (user_id, food_id)
);

CREATE INDEX ix_body_user_date ON BodyComposition(user_id, measured_date, body_id);

CREATE INDEX ix_exercise_user_date ON ExerciseLog(user_id, exercies_date);

CREATE INDEX ix_food_market ON Food(market,is_active);

CREATE INDEX ix_food_name ON Food(food_name);

CREATE INDEX ix_meal_cheat_date ON MealLog(user_id, is_cheat_day, meal_date);

CREATE INDEX ix_meal_user_date ON MealLog(user_id, meal_date);

CREATE INDEX ix_reset_user ON PasswordReset(user_id);

CREATE UNIQUE INDEX uq_progress_period ON ProgressAnalysis(user_id, period_start, period_end);
CREATE VIRTUAL TABLE FoodSearch USING fts5(
    food_name, original_name, brand,
    content='Food', content_rowid='food_id', tokenize='trigram'
);

CREATE TRIGGER food_search_insert AFTER INSERT ON Food BEGIN
    INSERT INTO FoodSearch(rowid, food_name, original_name, brand)
    VALUES (new.food_id, new.food_name, new.original_name, new.brand);
END;

CREATE TRIGGER food_search_delete AFTER DELETE ON Food BEGIN
    INSERT INTO FoodSearch(FoodSearch, rowid, food_name, original_name, brand)
    VALUES ('delete', old.food_id, old.food_name, old.original_name, old.brand);
END;

CREATE TRIGGER food_search_update AFTER UPDATE OF food_name, original_name, brand ON Food BEGIN
    INSERT INTO FoodSearch(FoodSearch, rowid, food_name, original_name, brand)
    VALUES ('delete', old.food_id, old.food_name, old.original_name, old.brand);
    INSERT INTO FoodSearch(rowid, food_name, original_name, brand)
    VALUES (new.food_id, new.food_name, new.original_name, new.brand);
END;

CREATE TABLE IdempotencyRequest (
    user_id INTEGER NOT NULL REFERENCES "User"(user_id) ON DELETE CASCADE,
    endpoint VARCHAR(30) NOT NULL,
    request_key VARCHAR(128) NOT NULL,
    request_hash CHAR(64) NOT NULL,
    record_id INTEGER NOT NULL,
    PRIMARY KEY (user_id, endpoint, request_key)
);

CREATE TABLE OnboardingProfile (
 user_id INTEGER PRIMARY KEY REFERENCES "User"(user_id) ON DELETE CASCADE,
 settings TEXT NOT NULL DEFAULT '{}',
 draft TEXT,
 step INTEGER NOT NULL DEFAULT 0 CHECK(step BETWEEN 0 AND 11),
 completed BOOLEAN NOT NULL DEFAULT 0 CHECK(completed IN (0,1))
);
PRAGMA user_version = 6;
COMMIT;
