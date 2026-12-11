from datetime import timedelta
from .logic import STRATEGIES
from .validation import require

REFERENCES = [
 {'id':'ACSM2026','url':'https://pubmed.ncbi.nlm.nih.gov/41843416/','application':'주요 근육군 주 2회 이상, 근비대에서 주간 운동량의 중요성'},
 {'id':'ACSM2009','url':'https://pubmed.ncbi.nlm.nih.gov/19204579/','application':'목표 반복을 초과할 때 점진적 중량 증가. 구체적 자동 판정은 프로젝트 정책'},
 {'id':'CURRIER2023','url':'https://pubmed.ncbi.nlm.nih.gov/37414459/','application':'근비대의 다중 세트, 근력의 높은 부하에 관한 근거'},
 {'id':'WHO2020','url':'https://www.who.int/europe/news-room/fact-sheets/item/physical-activity','application':'성인의 주간 중강도 환산 유산소 150~300분'}
]

def progression(history, today, sets=3, low=8, high=12, lower_body=False):
    recent=sorted((r for r in history if r['exercise_date']<=today),key=lambda r:(r['exercise_date'],r['exercise_id']),reverse=True)
    # Multiple entries on one day do not constitute consecutive sessions.
    sessions=[];seen=set()
    for row in recent:
        if row['exercise_date'] not in seen:sessions.append(row);seen.add(row['exercise_date'])
    base={'recommended_weight_kg':None,'target_sets':sets,'target_reps_min':low,'target_reps_max':high,'increase_percent':0,'evidence_ids':['ACSM2009'],'policy':'healthtrack_double_progression_v1'}
    if not sessions:return {**base,'action':'choose_starting_load','message':'8~12회를 안정된 자세로 수행하고 2~3회 여유가 남는 중량부터 기록해 주세요.'}
    last=sessions[0];weight=last.get('weight')
    if last.get('pain'):return {**base,'action':'stop_and_review','message':'최근 통증 기록이 있어 자동 증량을 보류합니다. 통증을 유발하는 운동을 중단하고 원인을 확인해 주세요.'}
    if weight is None or weight<=0:return {**base,'action':'increase_repetitions','message':'맨몸 또는 중량 미입력 기록입니다. 자세를 유지하며 반복 수를 먼저 늘려 주세요.'}
    base['recommended_weight_kg']=weight
    if (today-last['exercise_date']).days>21:return {**base,'action':'reassess_after_break','message':'3주 넘게 기록이 없어 이전 중량을 자동 증량하지 않습니다. 재시작 중량을 확인해 주세요.'}
    if last.get('rir') is None:return {**base,'action':'record_effort','message':'남은 반복 여유(RIR)가 없어 증량을 보류합니다. 세트 전체의 최소 반복 수와 최소 RIR을 기록해 주세요.'}
    if last['reps']<low or last['rir']<1:return {**base,'action':'reduce_or_hold','message':'반복 수가 부족하거나 여유가 없습니다. 중량을 유지하거나 낮추고 자세와 회복 상태를 확인해 주세요.'}
    good=lambda r:r.get('weight')==weight and (r.get('sets') or 0)>=sets and (r.get('reps') or 0)>=high+1 and r.get('rir') is not None and r['rir']>=2 and not r.get('pain')
    if len(sessions)>=2 and all(good(r) for r in sessions[:2]) and (sessions[0]['exercise_date']-sessions[1]['exercise_date']).days<=14:
        pct=5 if lower_body else 2.5
        return {**base,'action':'increase_load','increase_percent':pct,'recommended_weight_kg':round(weight*(1+pct/100),2),'target_reps_min':low,'message':f'서로 다른 최근 2회에서 목표 상한을 초과했습니다. 중량 {pct:g}% 증가를 검토하고 반복 수는 8회부터 다시 시작하세요. 장비 최소 단위가 제안폭보다 크면 현재 중량을 유지하세요.'}
    return {**base,'action':'increase_repetitions','message':'중량을 유지하고 8~12회 범위에서 반복 수를 늘려 주세요. 2회 연속 여유 있게 상한을 초과하면 증량을 검토합니다.'}


def evidence_routine(templates, goal, start, today, days=3, minutes=60, experience='beginner', equipment='gym', history=()):
    require(experience in ('beginner','intermediate','advanced'),'운동 수준을 다시 선택해 주세요.')
    require(equipment in ('gym','home','home_gym','small','bodyweight'),'운동 환경을 다시 선택해 주세요.')
    require(1<=days<=7 and 20<=minutes<=120,'주 1~7일, 회당 20~120분 범위입니다.')
    cardio=sorted([t for t in templates if t['exercise_type']=='cardio'],key=lambda t:(t.get('met_value') or 99,t['template_id']))
    strength=[t for t in templates if t['exercise_type']=='weight' and t.get('exercise_key') and (equipment=='gym' or t.get('equipment') in (('bodyweight',) if equipment=='bodyweight' else ('bodyweight','dumbbell')))]
    require(cardio and strength,'국내·운동 확장 카탈로그 시딩이 필요합니다.',409)
    offsets={1:[0],2:[0,3],3:[0,2,4],4:[0,1,3,4],5:[0,1,2,4,5],6:[0,1,2,3,4,5],7:[0,1,2,3,4,5,6]}[days]
    splits=['full']*days if days<4 else ['upper','lower','upper','lower'] if days==4 else ['upper','lower','cardio','upper','lower'] if days==5 else ['upper','lower','cardio','upper','lower','cardio'] if days==6 else ['upper','lower','cardio','upper','lower','cardio','recovery']
    scheduled=[];volume={};equivalent=0;warnings=[]
    ratio=STRATEGIES[goal][1]
    sets=2 if experience=='beginner' or goal in ('diet','maintain') else 3
    for i,(offset,split) in enumerate(zip(offsets,splits)):
        if split=='recovery':
            scheduled.append({'date':start+timedelta(days=offset),'split':'recovery','duration_min':0,'warmup_recovery_min':0,'exercises':[]})
            warnings.append('주 7일 설정에는 회복일 1일을 포함합니다. 매일 고강도 운동을 의미하지 않습니다.')
            continue
        warmup=5;available=minutes-warmup
        cm=available if split=='cardio' else round(available*ratio)
        sm=available-cm
        patterns={'full':['squat','push','pull','hinge','core'],'upper':['push','pull'],'lower':['squat','hinge','core'],'cardio':[]}[split]
        selected=[]
        for pattern in patterns:
            choices=[t for t in strength if t['movement_pattern']==pattern]
            if choices:selected.append(choices[(i//2)%len(choices)])
        # Budget three minutes per set, including rest and setup. Never invent unlimited time.
        capacity=sm//3
        if capacity<len(selected)*sets:warnings.append('회당 시간에 맞춰 운동량을 줄였습니다. 근육군별 주간 세트 수를 확인해 주세요.')
        selected=selected[:capacity]
        allocation=[1]*len(selected)
        for _ in range(max(0,capacity-len(selected))):
            candidates=[j for j,n in enumerate(allocation) if n<sets]
            if not candidates:break
            allocation[min(candidates,key=lambda j:allocation[j])]+=1
        items=[]
        for t,n in zip(selected,allocation):
            same=[r for r in history if r.get('exercise_key')==t['exercise_key']]
            progress=progression(same,today,n,lower_body=t['movement_pattern'] in ('squat','hinge'))
            blocked=progress['action']=='stop_and_review'
            if blocked:n=0
            items.append({'status':'paused_pain' if blocked else 'planned','template_id':t['template_id'],'exercise_key':t['exercise_key'],'exercise_name':t['exercise_name'],'exercise_type':'weight','target_muscle':t['target_muscle'],'sets':n,'reps':8,'reps_max':12,'rest_seconds':120,'rir_target_min':2,'rir_target_max':3,'duration_min':n*3,'progression':progress})
            volume[t['target_muscle']]=volume.get(t['target_muscle'],0)+n
        # Any unused strength time remains warm-up/recovery time, not fabricated exercise time.
        used=sum(x['duration_min'] for x in items)
        c=cardio[0]  # moderate default; avoid automatically prescribing high intensity
        met=c.get('met_value') or 3.8
        equivalent+=cm*(2 if met>=6 else 1 if met>=3 else 0)
        items.append({'template_id':c['template_id'],'exercise_name':c['exercise_name'],'exercise_type':'cardio','duration_min':cm,'sets':None,'reps':None,'intensity':'중강도: 대화 가능한 속도','met':met})
        scheduled.append({'date':start+timedelta(days=offset),'split':split,'duration_min':minutes,'warmup_recovery_min':minutes-used-cm,'exercises':items})
    target=200 if goal=='diet' else 150
    if equivalent<150:warnings.append('계획된 유산소만으로 주 150분 중강도 환산 기준에 못 미칩니다. 일상 걷기를 더하고 서서히 늘려 주세요.')
    return {'goal_type':goal,'training_days':days,'total_duration_min':sum(d['duration_min'] for d in scheduled),'cardio_ratio':ratio,'strength_ratio':round(1-ratio,2),'experience':experience,'equipment':equipment,'schedule':scheduled,'weekly_sets_by_target':volume,'aerobic':{'planned_moderate_equivalent_min':equivalent,'health_reference_min':150,'project_goal_min':target,'additional_moderate_minutes':max(0,target-equivalent)},'hypertrophy_reference_sets_per_muscle':10,'warnings':list(dict.fromkeys(warnings)),'policy':'healthtrack_evidence_routine_v2','references':REFERENCES,'guidance':'건강한 성인의 일반 운동 안내입니다. 목표별 시간 비율은 기존 설계 정책이며 논문의 최적 비율을 의미하지 않습니다. 시간·장비에 따라 주간 권장량에 못 미칠 수 있습니다.'}


def exercise_metrics(record, age=None):
    strength=record.get('exercise_type')=='weight'
    volume=round((record.get('weight') or 0)*(record.get('sets') or 0)*(record.get('reps') or 0),2) if strength and record.get('weight') is not None else None
    speed=round(record['distance']/(record['duration']/60),2) if not strength and record.get('distance') is not None and record['duration']>0 else None
    heart=record.get('heart_rate');intensity=None;percent=None
    if heart is not None and age is not None:
        percent=round(heart/(208-.7*age)*100,1)
        intensity='low' if percent<64 else 'moderate' if percent<77 else 'vigorous' if percent<96 else 'very_high'
    return {'volume_kg':volume,'average_speed_kmh':speed,'heart_rate_intensity':intensity,'estimated_max_hr_percent':percent,'completion_percent':round(min(100,record['sets']/record['planned_sets']*100),2) if strength and record.get('planned_sets') and record.get('sets') else None,'intensity_note':'208−0.7×나이로 추정한 최대심박수 기준 참고 분류입니다. 개인 실측 강도가 아닙니다.'}


def summarize_exercise(records):
    by_part={};by_type={};by_day={}
    for r in records:
        kind=r['exercise_type'];part=r.get('target_muscle') or '미분류';day=r['exercise_date'].isoformat()
        by_type[kind]=round(by_type.get(kind,0)+r['duration'],2)
        by_day[day]=round(by_day.get(day,0)+r['duration'],2)
        if r.get('volume_kg') is not None:by_part[part]=round(by_part.get(part,0)+r['volume_kg'],2)
    return {'training_days':len(by_day),'record_count':len(records),'volume_kg_by_target':by_part,'duration_min_by_type':by_type,'duration_min_by_date':by_day,'total_volume_kg':round(sum(by_part.values()),2)}
