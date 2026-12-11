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
 await go('exercise');await click('+ 운동 기록');await page.locator('#exercise-library-body .exercise-choice').first().waitFor();
 await check('여섯 부위와 기구 필터',async()=>{
  for(const label of ['가슴운동','어깨운동','등운동','팔운동','하체운동','복근운동']){await click(label);assert.ok(await page.locator('[data-pick-exercise]').count()>=8,label)}
  await click('가슴운동');await page.locator('#library-equipment').selectOption('cable');assert.ok((await page.locator('.exercise-choice').allInnerTexts()).every(x=>x.includes('케이블')));
  await page.locator('#library-equipment').selectOption('all');
 });
 await check('운동 터치 후 검색 없이 기록 저장·최근 중량 재사용',async()=>{
  await page.locator('.exercise-choice').filter({hasText:'인클라인 벤치프레스'}).click();
  const d=page.getByRole('dialog');assert.equal(await d.locator('#exercise-query').count(),0);
  await d.locator('[name=weight]').fill('40');await d.getByRole('button',{name:'운동 저장',exact:true}).click();
  await page.locator('.record-row').filter({hasText:'인클라인 벤치프레스'}).waitFor();
  await page.locator('.exercise-choice').filter({hasText:'인클라인 벤치프레스'}).filter({hasText:'40kg'}).waitFor();
  await page.locator('.exercise-choice').filter({hasText:'인클라인 벤치프레스'}).click();assert.equal(await d.locator('[name=weight]').inputValue(),'40');await page.keyboard.press('Escape');
  await page.evaluate(()=>{document.activeElement?.blur();window.scrollTo(0,0)});await page.screenshot({path:path.join(out,'exercise-library.png'),fullPage:true});
 });
 await check('검색 필터 및 모바일 레이아웃',async()=>{
  await page.locator('#library-query').fill('케이블');assert.ok((await page.locator('.exercise-choice').allInnerTexts()).every(x=>x.includes('케이블')));
  await page.locator('#library-query').fill('');await page.setViewportSize({width:390,height:844});assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));await page.screenshot({path:path.join(out,'exercise-mobile.png'),fullPage:true});await page.setViewportSize({width:1440,height:1000});
 });
 await check('식단 재생성 시 주재료 변경과 4개 끼니 유지',async()=>{
  await go('meals');const selections=[];
  for(let i=0;i<3;i++){
   const response=page.waitForResponse(r=>r.url().includes('/meal-recommendations/generate')&&r.status()===200);await click('맞춤 식단 생성');const data=await(await response).json();await page.locator('[data-recommend]').first().waitFor();
   assert.equal(await page.locator('.recommend-tile').count(),4);
   selections.push(data.meals.lunch.items.filter(x=>['chicken','meat','fish','tofu'].includes(x.role)).map(x=>x.role).join());
  }
  assert.notEqual(selections[0],selections[1]);assert.notEqual(selections[1],selections[2]);await page.screenshot({path:path.join(out,'meal-variety.png'),fullPage:true});
 });assert.deepEqual(errors,[]);
}catch(e){console.error(e);process.exitCode=1;await page.screenshot({path:path.join(out,'failure.png'),fullPage:true})}
finally{await fs.writeFile(path.join(out,'browser-results.json'),JSON.stringify({checks,errors},null,2));await browser.close()}
