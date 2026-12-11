from pathlib import Path
import sqlite3
from sqlalchemy import create_engine, event, MetaData, URL
from sqlalchemy.orm import sessionmaker

ROOT = Path(__file__).resolve().parents[1]

def initialize(path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path)
    try:
        present = db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall()
        if not present:
            db.executescript((ROOT / 'database/healthtrack_schema.sql').read_text())
        version = db.execute('PRAGMA user_version').fetchone()[0]
        if version > 6:
            raise RuntimeError('지원하지 않는 DB 버전입니다.')
        if version == 0:
            db.executescript((ROOT / 'database/002_backend.sql').read_text())
        if version < 2:
            db.executescript((ROOT / 'database/003_completion.sql').read_text())
        if version < 3:
            db.executescript((ROOT / 'database/004_domestic_training.sql').read_text())
        if version < 4:
            db.executescript((ROOT / 'database/005_food_search.sql').read_text())
        if version < 5:
            db.executescript((ROOT / 'database/006_request_idempotency.sql').read_text())
        if version < 6:
            db.executescript((ROOT / 'database/007_onboarding.sql').read_text())
        if db.execute('PRAGMA foreign_key_check').fetchall():
            raise RuntimeError('DB 외래키 무결성을 확인해 주세요.')
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

def connect(path):
    engine = create_engine(URL.create('sqlite', database=str(path)), connect_args={'timeout': 10})
    @event.listens_for(engine, 'connect')
    def configure(db, _):
        db.execute('PRAGMA foreign_keys=ON')
    metadata = MetaData()
    metadata.reflect(bind=engine)
    return engine, metadata.tables, sessionmaker(bind=engine)
