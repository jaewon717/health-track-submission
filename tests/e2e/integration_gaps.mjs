import {completeSetup} from './onboarding-helper.mjs';
import fs from 'node:fs/promises';
import path from 'node:path';
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';

const require=createRequire(import.meta.url);
const {chromium}=require('playwright');
const root=path.resolve(import.meta.dirname,'../..');
const out=process.env.EVIDENCE_DIR||path.join(root,'docs/semester-2/system-integration/evidence');
await fs.mkdir(out,{recursive:true});
const browser=await chromium.launch({headless:true,...(process.env.CHROME_PATH?{executablePath:process.env.CHROME_PATH}:{})});
const context=await browser.newContext({viewport:{width:1440,height:1000}});
const page=await context.newPage();
page.setDefaultTimeout(12000);
const base=process.env.FRONTEND_URL||'http://127.0.0.1:5081';
const checks=[],responses=[],consoleErrors=[];
page.on('pageerror',e=>consoleErrors.push(e.message));
page.on('response',r=>{const u=new URL(r.url());if(u.pathname.startsWith('/api/'))responses.push({method:r.request().method(),path:u.pathname,status:r.status()})});
const go=async route=>{await page.goto(`${base}/#/${route}`);await page.locator('.loading').waitFor({state:'hidden'});};
const fill=async(name,value,scope=page)=>scope.locator(`[name="${name}"]`).fill(String(value));
const click=async(label,scope=page)=>scope.getByRole('button',{name:label,exact:true}).click();
async function check(name,fn){try{await fn();checks.push({name,passed:true});console.log('PASS',name)}catch(e){checks.push({name,passed:false,error:e.message});throw e}}
const email=`integration-${Date.now()}@example.test`,password='HealthTrack123!';
let recommendedId,recommendedName;
try{
  await go('register');
  await fill('name','통합 검증');await fill('email',email);await fill('password',password);await fill('confirm_password',password);await click('회원가입');
  await page.getByRole('heading',{name:'로그인'}).waitFor();
  await fill('email',email);await fill('password',password);await click('로그인');
  await page.waitForURL(/#\/(goals|dashboard)$/);await go('dashboard');await page.getByRole('heading',{name:/오늘도 건강한 하루/}).waitFor();
  await go('body');
  await page.getByRole('heading',{name:'체성분 분석'}).waitFor();
  await fill('height',175);await fill('weight',74);await fill('body_fat_rate',19);await fill('muscle_mass',32);await fill('age',24);await click('측정값 저장');
  await page.getByRole('cell',{name:'74 kg',exact:true}).waitFor();
  await go('goals');
  await completeSetup(page);

  await check('S07 추천 항목을 식단 기록에 저장',async()=>{
    await go('meals');const generation=page.waitForResponse(r=>r.url().includes('/meal-recommendations/generate')&&r.status()===200);await click('맞춤 식단 생성');
    const first=page.locator('[data-recommend]').first();
    await first.waitFor({timeout:30000});
    const token=await first.getAttribute('data-recommend');
    recommendedId=Number(token.split(':')[1]);
    const plan=await (await generation).json();
    recommendedName=plan.meals.breakfast.items.find(i=>i.food_id===recommendedId).food_name;
    await first.click();
    await first.getByText('기록 완료').waitFor().catch(async()=>assert.equal(await first.innerText(),'기록 완료'));
    await click('식단 기록');
    await page.locator('.record-row').first().waitFor();
    assert.ok((await page.locator('.record-row').allInnerTexts()).some(x=>x.includes(recommendedName)));
    await page.screenshot({path:path.join(out,'S07-recommendation-record.png'),fullPage:true});
  });

  await check('S04 화면 알레르기 설정이 추천 결과에서 제외됨',async()=>{
    await go('profile');await click('+ 음식 추가');
    const dialog=page.getByRole('dialog');
    await dialog.getByRole('textbox',{name:'음식 검색어'}).fill(recommendedName);
    const response=page.waitForResponse(r=>r.url().includes('/api/foods/search?')&&r.status()===200);
    await click('검색',dialog);
    const firstPage=await (await response).json();
    let index=firstPage.items.findIndex(f=>f.food_id===recommendedId);
    assert.ok(index>=0,`추천 음식 ID ${recommendedId} 검색 결과 첫 페이지에 없음`);
    await dialog.locator(`[data-food="${index}"]`).click();
    await dialog.locator('[name="pref_type"]').selectOption('A');
    await click('설정 저장',dialog);
    await page.locator('#main').getByText('알레르기 음식',{exact:true}).waitFor();
    await go('meals');await click('맞춤 식단');await click('맞춤 식단 생성');
    await page.locator('[data-recommend]').first().waitFor({timeout:30000});
    const ids=await page.locator('[data-recommend]').evaluateAll(elements=>elements.map(e=>Number(e.dataset.recommend.split(':')[1])));
    assert.ok(!ids.includes(recommendedId),`알레르기 음식 ID ${recommendedId}가 추천 결과에 포함됨`);
    await page.screenshot({path:path.join(out,'S04-allergy-filter.png'),fullPage:true});
  });
  assert.deepEqual(consoleErrors,[]);
}catch(error){console.error(error);process.exitCode=1;await page.screenshot({path:path.join(out,'failure.png'),fullPage:true});}
finally{
  await fs.writeFile(path.join(out,'browser-results.json'),JSON.stringify({executed_at:new Date().toISOString(),browser:await browser.version(),checks,console_errors:consoleErrors},null,2));
  await fs.writeFile(path.join(out,'browser-http-status.json'),JSON.stringify(responses,null,2));
  await browser.close();
}
