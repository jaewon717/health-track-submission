BEGIN IMMEDIATE;

CREATE VIRTUAL TABLE FoodSearch USING fts5(
    food_name, original_name, brand,
    content='Food', content_rowid='food_id', tokenize='trigram'
);
INSERT INTO FoodSearch(FoodSearch) VALUES('rebuild');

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

PRAGMA user_version = 4;
COMMIT;
