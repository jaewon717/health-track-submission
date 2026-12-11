"""Isolated browser-test server. Never opens the development database."""
import json
import os
import secrets
import tempfile
from pathlib import Path
from backend.app import create_app
from backend.db import initialize
from backend.manage import seed_catalog

root = Path(__file__).resolve().parents[2]
with tempfile.TemporaryDirectory(prefix='healthtrack-browser-') as directory:
    db = Path(directory) / 'browser.sqlite3'
    initialize(db)
    master = json.loads((root / 'database/master_catalog.json').read_text())
    seed_catalog(db, {'foods': [], 'exercises': master['exercises']})
    seed_catalog(db, json.loads((root / 'database/domestic_catalog.json').read_text()))
    seed_catalog(db, json.loads((root / 'database/fitness_supplement.json').read_text()))
    seed_catalog(db, json.loads((root / 'database/exercise_library.json').read_text()))
    seed_catalog(db, json.loads((root / 'database/cardio_supplement.json').read_text()))
    app = create_app({'DATABASE': str(db), 'SECRET_KEY': secrets.token_urlsafe(48), 'BCRYPT_ROUNDS': 4})
    app.run(host='127.0.0.1', port=int(os.getenv('HEALTHTRACK_E2E_PORT','5081')), use_reloader=False)
