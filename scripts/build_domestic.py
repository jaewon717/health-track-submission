"""Build a gram-based catalog from public data portal JSON download pages."""
import argparse
import hashlib
import json
import math
import re
from pathlib import Path

SOURCE='https://www.data.go.kr/data/15100064/standard.do'
ROOT=Path(__file__).resolve().parents[1]

def parse_food(row):
    if str(row.get('NUT_CON_SRTR_QUA','')).strip().lower() != '100g':
        return None, 'unsupported_basis'
    try:
        values=[float(row[k]) for k in ('ENERC','CHOCDF','PROT','FATCE')]
    except (ValueError,TypeError,KeyError):return None,'missing_nutrients'
    if not all(math.isfinite(v) and v>=0 for v in values) or values[0]>1000 or any(v>100 for v in values[1:]):return None,'invalid_nutrients'
    code,name=str(row.get('FOOD_CD','')).strip(),str(row.get('FOOD_NM','')).strip()
    if not code or not name or len(name)>100:return None,'invalid_identity'
    serving=re.fullmatch(r'\s*([0-9]+(?:\.[0-9]+)?)\s*g\s*',str(row.get('FOOD_SIZE','')),re.I)
    brands=[str(row.get(k,'')).strip() for k in ('MKR_NM','COMPANY_NM')]
    brand=' '.join(dict.fromkeys(b for b in brands if b and b!='해당없음')) or None
    fid=100000000+int(hashlib.sha256(code.encode()).hexdigest()[:8],16)%1800000000
    return dict(food_id=fid,food_name=name,category=row.get('TYPE_NM') or '국내식품',calories_per_100g=values[0],carb_per_100g=values[1],protein_per_100g=values[2],fat_per_100g=values[3],source_id='KR:'+code,source_url=SOURCE,original_name=name,brand=brand,market='KR',serving_g=float(serving[1]) if serving and float(serving[1])>0 else None,source_date=row.get('CRTR_YMD'),is_demo=False,is_active=True),None

def build(paths):
    from collections import Counter
    rejected=Counter();foods={};ids={};duplicates=0
    for path in paths:
        data=json.loads(path.read_text())
        for row in data:
            food,reason=parse_food(row)
            if reason:rejected[reason]+=1;continue
            code=food['source_id']
            if food['food_id'] in ids and ids[food['food_id']]!=code:raise ValueError('Food ID collision')
            ids[food['food_id']]=code
            if code in foods:
                duplicates+=1
                if foods[code]!=food:raise ValueError('Conflicting duplicate source code: '+code)
            foods[code]=food
    return list(foods.values()),dict(rejected),duplicates

def exercise_catalog():
    entries=[('bench_press','벤치프레스','가슴','barbell','push'),('seated_row','시티드 로우','등','machine','pull'),('shoulder_press','덤벨 숄더프레스','어깨','dumbbell','push'),('lat_pulldown','랫풀다운','등','machine','pull'),('squat','바벨 스쿼트','하체','barbell','squat'),('romanian_deadlift','루마니안 데드리프트','하체','barbell','hinge'),('leg_press','레그프레스','하체','machine','squat'),('dumbbell_row','덤벨 로우','등','dumbbell','pull'),('push_up','푸시업','가슴','bodyweight','push'),('bodyweight_squat','맨몸 스쿼트','하체','bodyweight','squat'),('glute_bridge','글루트 브리지','하체','bodyweight','hinge'),('dead_bug','데드버그','코어','bodyweight','core')]
    output=[]
    for i,(key,name,muscle,equipment,pattern) in enumerate(entries):
        for j,goal in enumerate(('diet','bulk','maintain','lean_mass')):
            body=equipment=='bodyweight'
            output.append(dict(template_id=5000+i*4+j,exercise_name=name,exercise_type='weight',target_muscle=muscle,goal_type=goal,met_value=3.0 if body else 3.5,source_id='02056' if body else '02054',source_url='https://pacompendium.com/conditioning-exercise/',exercise_key=key,equipment=equipment,movement_pattern=pattern,is_demo=False,is_active=True))
    return output

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('pages',type=Path,nargs='+');a=p.parse_args()
    foods,rejected,duplicates=build(a.pages)
    (ROOT/'database/domestic_catalog.json').write_text(json.dumps({'foods':foods,'exercises':exercise_catalog()},ensure_ascii=False,indent=2))
    meta={'source_url':SOURCE,'download_scope':'공개 그리드 다운로드 50000건, 전국 전체 데이터가 아님','accepted':len(foods),'excluded':rejected,'duplicate_rows':duplicates,'gram_basis_only':True,'source_files':{x.name:hashlib.sha256(x.read_bytes()).hexdigest() for x in a.pages},'exercise_note':'동작명·장비·부위는 프로젝트 분류. MET는 개별 종목 실측치가 아니라 일반 저항운동/맨몸운동 활동 분류의 추정값.'}
    (ROOT/'database/domestic_sources.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2));print(meta)
