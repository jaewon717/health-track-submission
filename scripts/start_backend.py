import argparse
import os
import sqlite3
import subprocess
import sys
from pathlib import Path


MIN_FOODS = 38855
MIN_EXERCISES = 288


def bootstrap_app(environ, start_response):
    if environ.get('PATH_INFO') == '/health':
        status = '200 OK'
        body = b'Deployment setup in progress'
    else:
        status = '503 Service Unavailable'
        body = b'Deployment setup in progress'
    start_response(status, [
        ('Content-Type', 'text/plain; charset=utf-8'),
        ('Content-Length', str(len(body))),
    ])
    return [body]


def prepare_database():
    if len(os.environ.get('JWT_SECRET', '').encode()) < 32:
        raise RuntimeError('JWT_SECRET은 32바이트 이상이어야 합니다.')
    data_dir = Path(os.environ['HEALTHTRACK_DATA_DIR']).resolve()
    database = Path(os.environ['DATABASE_PATH']).resolve()
    if not data_dir.is_dir() or not database.is_relative_to(data_dir):
        raise RuntimeError('DATABASE_PATH는 연결된 영구 저장 공간 안의 파일이어야 합니다.')

    version = None
    if database.exists():
        with sqlite3.connect(database) as connection:
            version = connection.execute('PRAGMA user_version').fetchone()[0]
    if version != 6:
        subprocess.run([sys.executable, '-m', 'backend.manage', 'init-db', '--database', str(database)], check=True)

    with sqlite3.connect(database) as connection:
        food_count = connection.execute('SELECT COUNT(*) FROM Food WHERE is_active = 1 AND is_demo = 0').fetchone()[0]
        exercise_count = connection.execute('SELECT COUNT(*) FROM ExerciseTemplate WHERE is_active = 1 AND is_demo = 0').fetchone()[0]
    if food_count < MIN_FOODS or exercise_count < MIN_EXERCISES:
        for command in ('seed-master', 'seed-domestic'):
            subprocess.run([sys.executable, '-m', 'backend.manage', command, '--database', str(database)], check=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--prepare-only', action='store_true')
    parser.add_argument('--bootstrap-only', action='store_true')
    args = parser.parse_args()
    port = int(os.environ.get('PORT', '10000'))
    if not 1 <= port <= 65535:
        raise ValueError('PORT는 1~65535 사이여야 합니다.')
    if args.bootstrap_only:
        os.execvp('gunicorn', [
            'gunicorn', '--bind', f'0.0.0.0:{port}', '--workers', '1',
            '--access-logfile', '-', '--error-logfile', '-',
            'scripts.start_backend:bootstrap_app',
        ])
    prepare_database()
    if args.prepare_only:
        return
    os.execvp('gunicorn', [
        'gunicorn', '--bind', f'0.0.0.0:{port}', '--workers', '1',
        '--threads', '4', '--access-logfile', '-', '--error-logfile', '-',
        'backend.app:create_app()',
    ])


if __name__ == '__main__':
    main()
