"""Create a NEW database only; never overwrite an existing database."""
import argparse
import sqlite3
from pathlib import Path

def create_database(path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    # Exclusive creation prevents accidental replacement of an existing DB.
    with path.open('xb'):
        pass
    try:
        with sqlite3.connect(path) as db:
            db.executescript(Path(__file__).with_name('schema_erd_draft.sql').read_text())
            if db.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
                raise RuntimeError('SQLite integrity check failed')
            if db.execute('PRAGMA foreign_key_check').fetchall():
                raise RuntimeError('Foreign key check failed')
    except Exception:
        path.unlink(missing_ok=True)
        raise
    finally:
        if 'db' in locals():
            db.close()
    return path

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('path', help='New SQLite database file path')
    args = parser.parse_args()
    print(f'Created: {create_database(args.path)}')
