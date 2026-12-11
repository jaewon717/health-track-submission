BEGIN IMMEDIATE;

CREATE TABLE IdempotencyRequest (
    user_id INTEGER NOT NULL REFERENCES "User"(user_id) ON DELETE CASCADE,
    endpoint VARCHAR(30) NOT NULL,
    request_key VARCHAR(128) NOT NULL,
    request_hash CHAR(64) NOT NULL,
    record_id INTEGER NOT NULL,
    PRIMARY KEY (user_id, endpoint, request_key)
);

PRAGMA user_version = 5;
COMMIT;
