import argparse
import csv
import hashlib
import io
import json
import re
import zipfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
URL='https://fdc.nal.usda.gov/fdc-datasets/FoodData_Central_sr_legacy_food_csv_2018-04.zip'


def build(archive):
    with zipfile.ZipFile(archive) as z:
        def rows(name):
            path=next(p for p in z.namelist() if p.endswith('/'+name))
            return csv.DictReader(io.TextIOWrapper(z.open(path),encoding='utf-8-sig'))
        nutrients={}
        fields={'1008':'calories_per_100g','1003':'protein_per_100g','1004':'fat_per_100g','1005':'carb_per_100g'}
        for r in rows('food_nutrient.csv'):
            if r['nutrient_id'] in fields and r['amount']:
                nutrients.setdefault(int(r['fdc_id']),{})[fields[r['nutrient_id']]]=float(r['amount'])
        categories={r['id']:r['description'] for r in rows('food_category.csv')}
        aliases=[('chicken','닭고기'),('breast','가슴살'),('rice','쌀'),('egg','달걀'),('banana','바나나'),('apple','사과'),('milk','우유'),('yogurt','요거트'),('tofu','두부'),('oats','귀리'),('oatmeal','오트밀'),('salmon','연어'),('tuna','참치'),('beef','소고기'),('pork','돼지고기'),('broccoli','브로콜리'),('spinach','시금치'),('potato','감자'),('almond','아몬드'),('bread','빵'),('orange','오렌지'),('carrot','당근'),('cabbage','양배추'),('strawberr','딸기'),('blueberr','블루베리')]
        foods=[]
        for r in rows('food.csv'):
            fid=int(r['fdc_id']); n=nutrients.get(fid,{})
            if len(n)!=4 or any(v<0 for v in n.values()):continue
            name=r['description']
            korean=' '.join(ko for en,ko in aliases if re.search(r'\b'+re.escape(en)+r'(?:s|ies)?\b',name.lower()))
            if 'rice, brown' in name.lower(): korean='현미 '+korean
            if 'chicken' in name.lower() and 'breast' in name.lower():korean='닭가슴살 '+korean
            foods.append(dict(food_id=fid,food_name=((korean+' | ') if korean else '')+name,original_name=name,category=categories.get(r['food_category_id'],'Other')[:50],source_id='FDC:'+str(fid),source_url=URL,is_demo=False,is_active=True,**n))
        for food in foods:food['food_name']=food['food_name'][:100]
    base=[
        ('17190',3.8,'보통 속도 평지 걷기 (약 4.5~5.5km/h)','cardio','하체','walking'),
        ('17200',4.8,'빠른 평지 걷기 (약 5.6~6.3km/h)','cardio','하체','walking'),
        ('12020',7.5,'조깅 (자율 속도)','cardio','전신','running'),
        ('12030',8.5,'달리기 (약 8.0~8.4km/h)','cardio','전신','running'),
        ('02048',5.0,'일립티컬 (중간 강도)','cardio','전신','conditioning-exercise'),
        ('02071',5.0,'고정식 로잉 (100W 미만)','cardio','전신','conditioning-exercise'),
        ('02054',3.5,'저항 운동 (여러 동작, 가변 저항)','weight','전신','conditioning-exercise'),
        ('02056',3.0,'맨몸 근력 운동 (일반 강도)','weight','전신','conditioning-exercise'),
        ('02052',5.0,'스쿼트·데드리프트 저항 운동','weight','하체·등','conditioning-exercise'),
        ('02050',6.0,'웨이트 트레이닝 (높은 강도)','weight','전신','conditioning-exercise'),
    ]
    exercises=[]
    for gi,goal in enumerate(('diet','bulk','maintain','lean_mass')):
        for i,(code,met,name,kind,muscle,page) in enumerate(base):
            exercises.append(dict(template_id=1000+gi*100+i,exercise_name=name,exercise_type=kind,target_muscle=muscle,goal_type=goal,met_value=met,source_id='COMPENDIUM2024:'+code,source_url='https://pacompendium.com/'+page+'/',is_demo=False,is_active=True))
    result={'description':'USDA SR Legacy의 완전한 4종 영양성분 행 및 2024 Adult Compendium 기반 운동. 한국어 검색어·부위·목표 연결은 프로젝트 편집 정보입니다.','foods':foods,'exercises':exercises}
    (ROOT/'database/master_catalog.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
    (ROOT/'database/master_sources.json').write_text(json.dumps({'food_source':URL,'dataset':'USDA SR Legacy April 2018','archive_sha256':hashlib.sha256(Path(archive).read_bytes()).hexdigest(),'nutrient_units':'kcal and g per 100g edible portion','nutrient_ids':fields,'food_count':len(foods),'exercise_count':len(exercises),'distinct_exercise_codes':len(base),'exercise_sources':['https://pacompendium.com/conditioning-exercise/','https://pacompendium.com/walking/','https://pacompendium.com/running/'],'food_license':'USDA FoodData Central public domain; https://fdc.nal.usda.gov/faq/','editorial_fields':['Korean search aliases','target_muscle','goal_type'],'excluded':'Rows missing energy, protein, fat or carbohydrate are omitted, not filled with zero.'},ensure_ascii=False,indent=2))
    print(f'Foods: {len(foods)}, exercise templates: {len(exercises)}')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('archive');build(p.parse_args().archive)
