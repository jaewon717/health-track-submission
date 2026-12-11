"""Recorded primary-muscle sets, with conservative planning references."""
from .exercise_library import GROUPS, group_for, catalog_items


def volume_feedback(records, previous, settings, goal, body, templates):
    experience=settings.get('experience','beginner')
    days=settings.get('days') or (goal or {}).get('weekly_exercise_target') or 3
    # Planning references, not a diagnosis or an individual physiological requirement.
    base=6 if experience=='beginner' else 10 if (goal or {}).get('goal_type')=='bulk' else 8
    target=min(base, max(2,days*2))
    equipment=settings.get('equipment','gym')
    blocked=bool(settings.get('pain_areas')) or any(r.get('pain') for r in records)
    items=catalog_items(templates)
    items=[t for t in items if equipment=='gym' or t.get('equipment') in (('bodyweight',) if equipment=='bodyweight' else ('bodyweight','dumbbell'))]
    result=[];unclassified=0
    for group,label in GROUPS.items():
        rows=[r for r in records if r['exercise_type']=='weight' and group_for(r.get('target_muscle'))==group]
        old=[r for r in previous if r['exercise_type']=='weight' and group_for(r.get('target_muscle'))==group]
        sets=sum(r.get('sets') or 0 for r in rows)
        previous_sets=sum(r.get('sets') or 0 for r in old)
        volume=sum((r.get('weight') or 0)*(r.get('sets') or 0)*(r.get('reps') or 0) for r in rows)
        missing=max(0,target-sets) if goal else None
        status='paused' if blocked else 'setup' if not goal else 'no_records' if not rows else 'below' if missing else 'met'
        choices=[t for t in items if t['group']==group]
        used={r.get('exercise_key') for r in rows}
        choices.sort(key=lambda t:(t['exercise_key'] in used,t['template_id']))
        suggestion=[]
        if missing and not blocked:
            for t in choices[:2]:
                suggestion.append({k:t[k] for k in ('template_id','exercise_key','exercise_name','exercise_type','target_muscle','equipment')})
                suggestion[-1].update({'suggested_sets':min(2 if experience=='beginner' else 3,missing),'reps_min':8,'reps_max':12})
        message=('통증·불편 부위가 있어 추가 운동 제안을 보류합니다.' if blocked else
                 '목표 설정 후 기준과 비교할 수 있어요.' if not goal else
                 f'기록 기준으로 {label} 운동이 {missing}세트 적어요. 다음 운동일에 후보 중 한 종목을 검토하세요.' if missing else
                 '설정된 주간 참고량에 도달했어요. 무리한 추가보다 회복을 확인하세요.')
        result.append({'group':group,'label':label,'sets':sets,'previous_sets':previous_sets,'sets_change':sets-previous_sets,
                       'volume_kg':round(volume,2),'training_days':len({r['exercise_date'] for r in rows}),
                       'reference_sets':target if goal else None,'remaining_sets':missing,'status':status,'message':message,
                       'suggestions':suggestion,'exercises':[{'name':r['exercise_name'],'date':r['exercise_date'],'sets':r.get('sets'),'reps':r.get('reps'),'weight':r.get('weight')} for r in rows]})
    unclassified=sum(1 for r in records if r['exercise_type']=='weight' and not group_for(r.get('target_muscle')))
    return {'groups':result,'total_sets':sum(x['sets'] for x in result),'unclassified_records':unclassified,
            'experience':experience,'training_days_target':days,'recommendations_paused':blocked,
            'body_context':{k:body.get(k) for k in ('weight','muscle_mass','body_fat_rate')} if body else None,
            'policy':'primary_muscle_sets_v1','note':'선택일 포함 최근 7일 · 주동근 기준 기록 세트입니다. 보조근 자극·세트 강도·미기록 운동은 반영하지 않습니다. 참고량은 목표·수준·주당 횟수에 따른 서비스 기준이며 체성분만으로 부족을 진단하지 않습니다. 후보는 둘 중 하나만 선택하고 회복 상태에 맞춰 진행하세요.'}
