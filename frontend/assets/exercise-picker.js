import {api,esc,icon,fmt} from './core.js';
let group='chest',equipment='all',query='';
export const pickerHTML=()=>`<section class="card exercise-library"><div class="row spread"><div><h2>어떤 운동을 하셨나요?</h2><p class="muted">부위를 고르고 운동을 누르면 바로 기록할 수 있어요.</p></div></div><div id="exercise-library-body" aria-live="polite">운동 목록을 불러오고 있습니다…</div></section>`;
export async function bindPicker(onSelect){
 const root=document.querySelector('#exercise-library-body'); if(!root)return;
 try{
  const data=await api('/exercises/library');if(!root.isConnected)return;
  const render=()=>{
   const matches=data.items.filter(x=>(group==='all'||x.group===group)&&(equipment==='all'||x.equipment===equipment)&&x.exercise_name.replaceAll(' ','').includes(query.replaceAll(' ','')));
   root.innerHTML=`<div class="exercise-chips" aria-label="운동 부위">${Object.entries({all:'전체',...Object.fromEntries(['chest','shoulders','back','arms','legs','core'].map(k=>[k,data.groups[k]]))}).map(([key,label])=>`<button type="button" class="exercise-chip ${group===key?'active':''}" aria-pressed="${group===key}" data-muscle="${key}">${esc(label)}${key==='all'?'':'운동'}</button>`).join('')}</div><div class="exercise-library-tools"><label>기구<select id="library-equipment">${Object.entries({all:'모든 기구',...data.equipment}).map(([key,label])=>`<option value="${key}" ${equipment===key?'selected':''}>${esc(label)}</option>`).join('')}</select></label><label>운동 찾기<input id="library-query" type="search" placeholder="운동명으로 빠르게 찾기" value="${esc(query)}"></label></div><div class="row spread"><strong>${esc(data.groups[group]||'전체')} 운동 <span class="muted">${matches.length}개</span></strong><small class="muted">이전 기록이 있으면 자동으로 불러옵니다.</small></div><div class="exercise-choice-grid">${matches.map(x=>`<button type="button" class="exercise-choice" data-pick-exercise="${x.template_id}"><span class="exercise-choice-icon" aria-hidden="true">${icon('exercise')}</span><span><strong>${esc(x.exercise_name)}</strong><small>${esc(x.equipment_label)} · ${esc(x.group_label)}</small>${x.last_record?`<small class="exercise-last">최근 ${fmt(x.last_record.sets)}세트 × ${fmt(x.last_record.reps)}회${x.last_record.weight!=null?` · ${fmt(x.last_record.weight,1)}kg`:''}</small>`:''}</span><span class="exercise-choice-plus" aria-hidden="true">＋</span></button>`).join('')||'<p class="muted">해당 조건의 운동이 없습니다. 다른 기구를 선택해 주세요.</p>'}</div>`;
   root.querySelectorAll('[data-muscle]').forEach(b=>b.onclick=()=>{group=b.dataset.muscle;render()});
   root.querySelector('#library-equipment').onchange=e=>{equipment=e.target.value;render()};
   root.querySelector('#library-query').oninput=e=>{const pos=e.target.selectionStart;query=e.target.value;render();const q=root.querySelector('#library-query');q.focus();if(pos!==null)q.setSelectionRange(pos,pos)};
   root.querySelectorAll('[data-pick-exercise]').forEach(b=>b.onclick=()=>onSelect(data.items.find(x=>x.template_id===Number(b.dataset.pickExercise))));
  };render();
 }catch(e){if(root.isConnected){root.innerHTML=`<p class="form-error">${esc(e.message)}</p><button type="button" class="btn secondary" id="library-retry">다시 불러오기</button>`;root.querySelector('#library-retry').onclick=()=>bindPicker(onSelect)}}
}
