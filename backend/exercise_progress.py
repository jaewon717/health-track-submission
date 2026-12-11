"""Compare sessions of the same exercise, never unrelated muscle-group loads."""
from .training import progression


def exercise_progress(records, end):
    grouped={}
    for r in records:
        if r['exercise_type']!='weight' or r['exercise_date']>end:
            continue
        key=r.get('exercise_key') or f"template:{r['template_id']}"
        grouped.setdefault(key,[]).append(r)
    result=[]
    for key,rows in grouped.items():
        days={}
        for r in rows: days.setdefault(r['exercise_date'],[]).append(r)
        history=[]
        for day,entries in sorted(days.items()):
            known=[r for r in entries if r.get('weight') is not None]
            top=max(known,key=lambda r:(r['weight'],r.get('reps') or 0)) if known else None
            history.append({'date':day,'weight':top['weight'] if top else None,
                            'top_reps':top.get('reps') if top else None,
                            'sets':sum(r.get('sets') or 0 for r in entries),
                            'repetitions':sum((r.get('sets') or 0)*(r.get('reps') or 0) for r in entries),
                            'volume':round(sum(r['weight']*(r.get('sets') or 0)*(r.get('reps') or 0) for r in known),2) if len(known)==len(entries) else None})
        latest=history[-1];previous=history[-2] if len(history)>1 else None
        delta={k:round(latest[k]-previous[k],2) if previous and latest[k] is not None and previous[k] is not None else None for k in ('weight','sets','repetitions','volume')}
        peak=max((h['weight'] for h in history if h['weight'] is not None),default=None)
        prior_peak=max((h['weight'] for h in history[:-1] if h['weight'] is not None),default=None)
        result.append({'exercise_key':key,'name':rows[-1]['exercise_name'],'target_muscle':rows[-1].get('target_muscle'),
                       'latest':latest,'previous':previous,'change':delta,'history':history,
                       'best_weight':peak,'new_best':prior_peak is not None and latest['weight'] is not None and latest['weight']>prior_peak,
                       'guidance':progression(rows,end)})
    return sorted(result,key=lambda r:(r['latest']['date'],r['name']),reverse=True)
