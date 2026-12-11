import argparse
import json
import os
import secrets
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from dotenv import load_dotenv
from sqlalchemy import insert, select, update
from .db import ROOT, initialize, connect
from .validation import number, string, choice, require
from .logic import ADJUSTMENTS


def seed_catalog(path, catalog, deactivate_demo=False):
    foods, exercises = catalog.get('foods'), catalog.get('exercises')
    require(isinstance(foods, list) and isinstance(exercises, list), 'foods와 exercises 배열이 필요합니다.')
    clean_foods, clean_exercises = [], []
    for food in foods:
        clean_foods.append(dict(food_id=number(food, 'food_id', 1, 2147483647, integer=True), food_name=string(food, 'food_name', 100), category=string(food, 'category', 50), **{k:number(food, k, 0, 10000) for k in ('calories_per_100g','carb_per_100g','protein_per_100g','fat_per_100g')}))
    for exercise in exercises:
        clean_exercises.append(dict(template_id=number(exercise, 'template_id', 1, 2147483647, integer=True), exercise_type=choice(exercise, 'exercise_type', ('cardio', 'weight')), exercise_name=string(exercise, 'exercise_name', 100), target_muscle=string(exercise, 'target_muscle', 100), goal_type=choice(exercise, 'goal_type', ADJUSTMENTS), met_value=number(exercise, 'met_value', .1, 30)))
    for original, clean in zip(foods, clean_foods):
        clean.update({k:original.get(k) for k in ('source_id','source_url','original_name','brand','market','serving_g','source_date')})
        clean.update(is_demo=bool(original.get('is_demo',clean['food_name'].startswith('검증용 '))),is_active=bool(original.get('is_active',True)))
    for original, clean in zip(exercises, clean_exercises):
        clean.update({k:original.get(k) for k in ('source_id','source_url','exercise_key','equipment','movement_pattern')})
        clean.update(is_demo=bool(original.get('is_demo',clean['exercise_name'].startswith('검증용 '))),is_active=bool(original.get('is_active',True)))
    engine, tables, sessions = connect(path)
    try:
        with sessions.begin() as session:
            for name, items, key in [('Food', clean_foods, 'food_id'), ('ExerciseTemplate', clean_exercises, 'template_id')]:
                table = tables[name]
                for item in items:
                    existing = session.execute(select(table).where(table.c[key] == item[key])).mappings().first()
                    if existing:
                        require(all(existing[k] == v for k,v in item.items() if k not in ('is_demo','is_active')),  f'{name} ID {item[key]}에 다른 데이터가 있습니다. 기존 항목은 변경하지 않습니다.', 409)
                        session.execute(update(table).where(table.c[key]==item[key]).values(is_demo=item['is_demo'],is_active=item['is_active']))
                    else:
                        session.execute(insert(table).values(**item))
            if deactivate_demo:
                for name in ('Food','ExerciseTemplate'):
                    table=tables[name]
                    session.execute(update(table).where(table.c.is_demo==True).values(is_active=False))
    finally:
        engine.dispose()
    return len(clean_foods), len(clean_exercises)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('command', choices=['init-db', 'seed-demo', 'seed-master', 'seed-domestic', 'import-catalog', 'create-env'])
    parser.add_argument('--database')
    parser.add_argument('--file')
    args = parser.parse_args()
    load_dotenv(ROOT / '.env')
    path = Path(args.database or os.getenv('DATABASE_PATH', str(ROOT / 'instance/healthtrack.sqlite3'))).resolve()
    if args.command == 'create-env':
        with (ROOT / '.env').open('x') as file:
            file.write(f'JWT_SECRET={secrets.token_urlsafe(48)}\n')
        (ROOT / '.env').chmod(0o600)
        print('.env 생성 완료 (기존 파일은 덮어쓰지 않습니다.)')
    elif args.command == 'init-db':
        if path.is_file():
            backup = path.with_name(path.name + '.' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%f') + '.bak')
            with sqlite3.connect(path) as source, sqlite3.connect(backup) as target:
                source.backup(target)
            print(f'백업: {backup}')
        initialize(path)
        print(f'DB 준비 완료: {path}')
    else:
        if args.command == 'seed-master':
            source = ROOT / 'database/master_catalog.json'
        elif args.command == 'seed-domestic':
            source = ROOT / 'database/domestic_catalog.json'
        elif args.command == 'seed-demo':
            source = ROOT / 'database/demo_catalog.json'
        else:
            parser.error('--file 경로가 필요합니다.') if not args.file else None
            source = Path(args.file)
        if not source.exists() and source.name in ('master_catalog.json', 'domestic_catalog.json'):
            from scripts.prepare_catalogs import prepare
            prepare()
        counts = seed_catalog(path, json.loads(source.read_text()), deactivate_demo=args.command in ('seed-master','seed-domestic'))
        if args.command == 'seed-domestic':
            for name in ('fitness_supplement.json', 'exercise_library.json', 'cardio_supplement.json'):
                supplement = json.loads((ROOT / 'database' / name).read_text())
                added = seed_catalog(path, supplement)
                counts = (counts[0] + added[0], counts[1] + added[1])
        print(f'카탈로그 확인 완료: 음식 {counts[0]}개, 운동 {counts[1]}개')


if __name__ == '__main__':
    main()
