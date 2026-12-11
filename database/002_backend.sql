PRAGMA foreign_keys = ON;
BEGIN IMMEDIATE;
ALTER TABLE Food ADD COLUMN food_name VARCHAR(100);
ALTER TABLE Goal ADD COLUMN weekly_exercise_target INTEGER;
ALTER TABLE MealRecommendation ADD COLUMN recommendation_date DATE;
ALTER TABLE MealRecommendation ADD COLUMN items_json TEXT;
ALTER TABLE ProgressAnalysis ADD COLUMN period_start DATE;
ALTER TABLE ProgressAnalysis ADD COLUMN period_end DATE;
CREATE UNIQUE INDEX uq_progress_period ON ProgressAnalysis(user_id, period_start, period_end);
CREATE INDEX ix_body_user_date ON BodyComposition(user_id, measured_date, body_id);
CREATE INDEX ix_meal_user_date ON MealLog(user_id, meal_date);
CREATE INDEX ix_exercise_user_date ON ExerciseLog(user_id, exercies_date);
CREATE TABLE BlacklistToken (
    jti VARCHAR(64) PRIMARY KEY NOT NULL,
    expires_at INTEGER NOT NULL,
    user_id INTEGER NOT NULL REFERENCES User(user_id)
);
PRAGMA user_version = 1;
COMMIT;
