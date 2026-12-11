GROUPS = {'chest':'가슴', 'shoulders':'어깨', 'back':'등', 'arms':'팔', 'legs':'하체', 'core':'복근'}
EQUIPMENT = {'barbell':'바벨','dumbbell':'덤벨','cable':'케이블','machine':'머신','smith':'스미스 머신','bodyweight':'맨몸','band':'밴드','kettlebell':'케틀벨'}

def group_for(muscle):
    for key,words in [('chest',('가슴',)),('shoulders',('어깨',)),('arms',('팔','이두','삼두')),('legs',('하체','둔근')),('core',('코어','복근')),('back',('등',))]:
        if any(w in (muscle or '') for w in words): return key
    return None

def catalog_items(records):
    seen=set(); result=[]
    for r in records:
        group=group_for(r['target_muscle']); key=r.get('exercise_key')
        if not group or not key or key in seen or r.get('is_demo') or not r.get('is_active',True):continue
        seen.add(key)
        result.append({**r,'group':group,'group_label':GROUPS[group],'equipment_label':EQUIPMENT.get(r.get('equipment'),'기타')})
    return result
