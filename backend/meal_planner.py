"""Portion-bounded meal combinations using the catalog's original nutrient values."""
from itertools import product
from random import SystemRandom

RNG = SystemRandom()
from .validation import require

FIELDS = ('calories_per_100g', 'carb_per_100g', 'protein_per_100g', 'fat_per_100g')
CATALOG = {
    'rice': [140552170, 811251639, 613295385, 399206864, 456103076],
    'bread': [771699375, 223698333, 1716914581, 698986626],
    'potato': [1806943524, 522873903],
    'chicken': [173772896, 1510569724, 465948767, 303563948, 966156294, 293573046, 344312040, 262188049, 372393465, 259121890],
    'meat': [537873772, 453458422, 1813786168],
    'fish': [699048372, 1898101240, 577639665, 299917266, 104770119],
    'tofu': [147599086, 363930268, 1093139683],
    'egg': [746041447, 1397158365, 528404564],
    'yogurt': [234979008, 560097536, 391151368],
    'vegetable': [421659246, 604656678, 1415683544, 1018327303, 1573215036, 389038251, 1145185966],
    'side': [218657681, 173161535],
    'seaweed': [207017191],
    'oil': [284156991],
    'fruit': [2000000904],
    'shake': [1462134342, 1128538140, 766477000],
}
PORTIONS = {
    'rice': (100,150,200,250,300), 'bread': (60,80,100,120),
    'potato': (100,150,200,250), 'chicken': (100,150,200),
    'meat': (100,150,200), 'fish': (100,150,200), 'tofu': (100,150,200),
    'egg': (50,100,150), 'yogurt': (100,150,200),
    'vegetable': (50,100,150), 'side': (30,50), 'seaweed': (2,4),
    'fruit': (118,), 'shake': (30,40), 'oil': (5,10),
}
TEMPLATES = {
    'breakfast': [('bread','egg','yogurt','vegetable'), ('potato','egg','yogurt'), ('rice','egg','tofu','vegetable'), ('rice','chicken','vegetable','oil'), ('bread','yogurt','chicken','vegetable')],
    'lunch': [('rice',p,'vegetable','side','seaweed') for p in ('chicken','meat','fish')],
    'dinner': [('rice',p,'vegetable','side') for p in ('meat','fish','chicken')],
    'snack': [('fruit','shake'), ('fruit','yogurt'), ('potato','yogurt'), ('potato','egg'), ('fruit','potato')],
}
TEMPLATES['lunch'].append(('rice','chicken','vegetable','side','oil'))
TEMPLATES['dinner'].append(('rice','chicken','vegetable','side','oil'))
# Tofu is an optional side, never the sole main protein at lunch or dinner.
for meal in ('lunch','dinner'):
    TEMPLATES[meal].extend(('rice',p,'vegetable','tofu') for p in ('chicken','meat','fish'))

# Bread/yoghurt meals use fresh salad or tomatoes and unseasoned smoked chicken.
WESTERN_VEGETABLES = {421659246, 604656678, 1018327303}
WESTERN_CHICKEN = {303563948, 966156294, 293573046}
RATIOS = {'breakfast': .25, 'lunch': .35, 'dinner': .30, 'snack': .10}


def plan(foods, preferences, target, recent_uses=None, recent_meals=None):
    recent_uses = recent_uses or {}
    recent_meals = recent_meals or {}
    role_by_id = {fid:role for role,ids in CATALOG.items() for fid in ids}
    def signature(roles, meal):
        if meal in ('lunch','dinner'):
            return tuple(r for r in roles if r in ('chicken','meat','fish','tofu'))
        return tuple(r for r in roles if r not in ('side','seaweed','oil','vegetable'))
    eligible = {f['food_id']: f for f in foods
                if preferences.get(f['food_id']) not in ('A','R')
                and f.get('is_active', True) and f.get('food_name')
                and all(f.get(k) is not None and f[k] >= 0 for k in FIELDS)
                and f['calories_per_100g'] > 0}
    pools = {role: [eligible[i] for i in ids if i in eligible] for role, ids in CATALOG.items()}
    # Small developer catalogs may use explicit role categories instead of public IDs.
    for f in eligible.values():
        role = {'grain':'rice','protein':'chicken','vegetable':'vegetable'}.get(f.get('category'))
        if role and f.get('is_demo'):
            pools[role].append(f)
    for pool in pools.values():
        RNG.shuffle(pool)
        pool.sort(key=lambda f: (recent_uses.get(f['food_id'],0), preferences.get(f['food_id']) != 'P'))
    require(any(pools.values()), '추천 가능한 음식이 없습니다. 음식 제한 설정과 식품 데이터를 확인해 주세요.', 404)
    goals = [target['target_calories'], target['carb_g'], target['protein_g'], target['fat_g']]
    result, used, used_roles = {}, set(), set()
    for meal, ratio in RATIOS.items():
        goal = [x*ratio for x in goals]
        snack_protein = min(goals[2]*.18, 25)
        goal[2] = snack_protein if meal == 'snack' else (goals[2]-snack_protein)*ratio/.9
        goal[3] = goals[3]*(.05 if meal == 'snack' else .95*ratio/.9)
        templates = TEMPLATES[meal]
        candidates = []
        for roles in templates:
            # Sides are optional; a missing main ingredient never becomes soup or porridge.
            roles = tuple(r for r in roles if r not in ('side','seaweed') or pools[r])
            if not all(pools[r] for r in roles):
                continue
            meal_pools = []
            for role in roles:
                pool = pools[role]
                if 'bread' in roles or 'yogurt' in roles:
                    if role == 'vegetable':
                        pool = [f for f in pool if f['food_id'] in WESTERN_VEGETABLES or f.get('is_demo')]
                    if role == 'chicken':
                        pool = [f for f in pool if f['food_id'] in WESTERN_CHICKEN or f.get('is_demo')]
                meal_pools.append(pool[:3])
            for selection in product(*meal_pools):
                amounts = [PORTIONS[r][len(PORTIONS[r])//2] for r in roles]
                def evaluate(values):
                    totals = [sum(f[k]*a/100 for f,a in zip(selection,values)) for k in FIELDS]
                    score = sum(w*((a-b)/max(b,10))**2 for w,a,b in zip((3,1.2,1.5,1),totals,goal))
                    return score, totals
                # Coordinate descent on discrete, edible portions, not equal food weights.
                for _ in range(3):
                    for index, role in enumerate(roles):
                        amounts[index] = min(PORTIONS[role], key=lambda a:evaluate(amounts[:index]+[a]+amounts[index+1:])[0])
                score, totals = evaluate(amounts)
                fit_score = score
                score += .025*sum(min(recent_uses.get(f['food_id'],0),10) for f in selection)
                score += .06*sum(f['food_id'] in used for f in selection)
                score += .12*sum(r in used_roles for r in roles if r in ('chicken','meat','fish','tofu'))
                score -= .02*sum(preferences.get(f['food_id'])=='P' for f in selection)
                candidates.append((score, roles, selection, amounts, totals, fit_score))
        if not candidates and all(pools[r] for r in ('rice','chicken','vegetable')) and all(f.get('is_demo') for f in eligible.values()):
            # Explicit demonstration data is never selected in the live domestic catalog.
            roles=('rice','chicken','vegetable'); selection=tuple(pools[r][0] for r in roles)
            amounts=[100,100,50]; totals=[sum(f[k]*a/100 for f,a in zip(selection,amounts)) for k in FIELDS]
            candidates=[(0,roles,selection,amounts,totals,0)]
        require(bool(candidates), '음식 제한을 반영한 균형 식단을 구성할 재료가 부족합니다. 제한을 유지한 채 다른 식품을 추가해 주세요.',404)
        best_fit = min(c[-1] for c in candidates)
        close = [c for c in candidates if c[-1] <= best_fit + .45]
        previous = signature([i.get('role') or role_by_id.get(i.get('food_id')) for i in recent_meals.get(meal,[])],meal)
        alternatives = [c for c in close if signature(c[1],meal) != previous]
        if previous and alternatives: close = alternatives
        best_score = min(c[0] for c in close)
        finalists = [c for c in close if c[0] <= best_score + .025]
        _, roles, selection, amounts, totals, _ = RNG.choice(finalists)
        items=[]
        for role,f,amount in zip(roles,selection,amounts):
            label=f'{amount}g'
            if role=='egg': label=f'약 {amount//50}개 ({amount}g)'
            if role=='fruit': label=f'약 1개 (껍질 제외 {amount}g)'
            if role=='oil': label=f'조리·드레싱용 {amount}g'
            if role=='shake': label=f'분말 {amount}g + 물 (프로틴 음료)'
            items.append({'food_id':f['food_id'],'food_name':f['food_name'],'amount':amount,'portion_label':label,'role':role})
            used.add(f['food_id'])
        used_roles.update(roles)
        result[meal]={'target_calories':round(goal[0],2),'calories':round(totals[0],2),'carbs':round(totals[1],2),'protein':round(totals[2],2),'fat':round(totals[3],2),'foods':[i['food_name'] for i in items],'items':items}
    return result
