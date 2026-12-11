import {completeSetup} from './onboarding-helper.mjs';
import {createRequire} from 'node:module';
import fs from 'node:fs/promises';
import path from 'node:path';
import assert from 'node:assert/strict';
const {chromium}=createRequire(import.meta.url)('playwright');
const base=process.env.FRONTEND_URL||'http://127.0.0.1:5081';
const out=path.resolve('docs/semester-2/08-touch-workflow/evidence');await fs.mkdir(out,{recursive:true});
const browser=await chromium.launch({headless:true,executablePath:process.env.CHROME_PATH});
const page=await browser.newPage({viewport:{width:1440,height:1000}});page.setDefaultTimeout(15000);
const errors=[],checks=[];page.on('pageerror',e=>errors.push(e.message));
const click=label=>page.getByRole('button',{name:label,exact:true}).click();
const go=async route=>{await page.goto(base+'/#/'+route)};
const check=async(name,fn)=>{await fn();checks.push({name,passed:true});console.log('PASS',name)};
try{
 const email=`picker-${Date.now()}@example.test`,password='HealthTrack123!';
 await go('register');for(const [k,v] of Object.entries({name:'운동 선택 검증',email,password,confirm_password:password}))await page.locator(`[name=${k}]`).fill(v);await click('회원가입');await page.getByRole('heading',{name:'로그인'}).waitFor();await page.locator('[name=email]').fill(email);await page.locator('[name=password]').fill(password);await click('로그인');await page.locator('[name=purpose]').first().waitFor();await completeSetup(page);
 await go('exercise');

 const today=new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Seoul',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());
 const before=n=>{const d=new Date(today+'T12:00:00Z');d.setUTCDate(d.getUTCDate()-n);return d.toISOString().slice(0,10)};
 const yesterday=before(1),old=before(8);
 const request=async(path,method='GET',body)=>page.evaluate(async({path,method,body})=>{const r=await fetch('/api'+path,{method,headers:{'Authorization':'Bearer '+sessionStorage.getItem('ht_token'),'Content-Type':'application/json'},...(body?{body:JSON.stringify(body)}:{})});return {status:r.status,data:await r.json()}},{path,method,body});
 assert.equal((await request('/body-composition','POST',{height:175,weight:74,age:24,sex:'male',body_fat_rate:19,muscle_mass:32,measured_date:before(14)})).status,201);
 await check('선택한 과거 날짜로 운동 저장 및 주간 집계',async()=>{
  await page.locator('#exercise-date').fill(yesterday);await page.locator('#exercise-date').dispatchEvent('change');
  await page.locator('.exercise-calendar strong').filter({hasText:yesterday}).waitFor();
  await click('+ 운동 기록');await page.locator('.exercise-choice').filter({hasText:'인클라인 벤치프레스'}).click();
  const d=page.getByRole('dialog');assert.equal(await d.locator('[name=exercise_date]').inputValue(),yesterday);await d.locator('[name=weight]').fill('40');await d.locator('[name=duration]').fill('15');await d.getByRole('button',{name:'운동 저장',exact:true}).click();
  await page.locator('.record-row').filter({hasText:'인클라인 벤치프레스'}).waitFor();
  const daily=await request('/exercise-logs?date='+yesterday);assert.equal(daily.data.logs.length,1);assert.equal(daily.data.logs[0].exercise_date,yesterday);
  const weekly=await request('/reports/weekly');assert.equal(weekly.data.exercise.duration_min_by_date[yesterday],15);
  await page.locator('[data-exercise-day]').filter({hasText:'오늘'}).first().click();await page.locator('.exercise-calendar strong').filter({hasText:today}).waitFor();assert.equal(await page.locator('.record-row').count(),0);
 });
 await check('기록 날짜 수정 시 이전 날짜와 주간 합계에서 이동',async()=>{
  await page.locator('#exercise-date').fill(yesterday);await page.locator('#exercise-date').dispatchEvent('change');await page.locator('[data-edit]').first().click();const d=page.getByRole('dialog');await d.locator('[name=exercise_date]').fill(old);await d.getByRole('button',{name:'수정 저장',exact:true}).click();await page.locator('.exercise-calendar strong').filter({hasText:old}).waitFor();
  assert.equal((await request('/reports/weekly')).data.exercise.record_count,0);
  assert.equal((await request('/reports/weekly?end_date='+old)).data.exercise.duration_min_by_date[old],15);
  await page.reload();await page.locator('[data-exercise-day]').first().waitFor();await page.locator('#exercise-date').fill(old);await page.locator('#exercise-date').dispatchEvent('change');await page.locator('.record-row').filter({hasText:'인클라인 벤치프레스'}).waitFor();
 });
 await check('유산소 예시와 선택 날짜·모바일 날짜 선택',async()=>{
  await click('유산소 운동');await page.getByPlaceholder('예: 천국의 계단, 걷기').fill('천국의 계단');await page.locator('#exercise-search').click();await page.locator('[data-ex]').first().waitFor();assert.ok((await page.locator('#exercise-results').innerText()).includes('천국의 계단'));assert.equal(await page.locator('#inline-exercise [name=exercise_date]').inputValue(),old);
  await page.setViewportSize({width:390,height:844});assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));await page.evaluate(()=>window.scrollTo(0,0));await page.screenshot({path:path.join(out,'exercise-calendar.png'),fullPage:true});
 });assert.deepEqual(errors,[]);
}catch(e){console.error(e);process.exitCode=1;await page.screenshot({path:path.join(out,'failure.png'),fullPage:true})}
finally{await fs.writeFile(path.join(out,'date-browser-results.json'),JSON.stringify({checks,errors},null,2));await browser.close()}
