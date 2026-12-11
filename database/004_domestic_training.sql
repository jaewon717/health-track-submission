PRAGMA foreign_keys = ON;
BEGIN IMMEDIATE;
ALTER TABLE Food ADD COLUMN brand TEXT;
ALTER TABLE Food ADD COLUMN market VARCHAR(10);
ALTER TABLE Food ADD COLUMN serving_g FLOAT CHECK(serving_g IS NULL OR serving_g > 0);
ALTER TABLE Food ADD COLUMN source_date VARCHAR(10);
ALTER TABLE ExerciseTemplate ADD COLUMN exercise_key VARCHAR(80);
ALTER TABLE ExerciseTemplate ADD COLUMN equipment VARCHAR(20);
ALTER TABLE ExerciseTemplate ADD COLUMN movement_pattern VARCHAR(20);
ALTER TABLE ExerciseLog ADD COLUMN rir INTEGER CHECK(rir IS NULL OR rir BETWEEN 0 AND 10);
ALTER TABLE ExerciseLog ADD COLUMN pain BOOLEAN NOT NULL DEFAULT 0 CHECK(pain IN (0,1));
ALTER TABLE ExerciseLog ADD COLUMN planned_sets INTEGER CHECK(planned_sets IS NULL OR planned_sets BETWEEN 1 AND 1000);
CREATE TABLE PasswordReset (
 reset_id INTEGER PRIMARY KEY AUTOINCREMENT,
 user_id INTEGER NOT NULL REFERENCES "User"(user_id) ON DELETE CASCADE,
 token_hash VARCHAR(64) NOT NULL UNIQUE,
 expires_at INTEGER NOT NULL,
 used BOOLEAN NOT NULL DEFAULT 0 CHECK(used IN (0,1))
);
CREATE INDEX ix_reset_user ON PasswordReset(user_id);
CREATE INDEX ix_food_market ON Food(market,is_active);
PRAGMA user_version = 3;
COMMIT;
