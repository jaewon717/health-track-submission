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

 await check('체성분 입력 후 진행도 반영과 모든 기간 선택',async()=>{
  await go('body');await page.locator('[name=weight]').fill('73');await page.locator('[name=body_fat_rate]').fill('18');await page.locator('[name=muscle_mass]').fill('32');await page.getByRole('button',{name:'측정값 저장',exact:true}).click();await page.getByRole('cell',{name:'73 kg',exact:true}).waitFor();
  await go('progress');await page.locator('#progress-period').waitFor();assert.equal(await page.locator('#progress-period option').count(),5);
  for(const period of ['monthly','quarterly','half_year','yearly']){
   await page.locator('#progress-period').selectOption(period);await page.getByRole('heading',{name:'체중 추이',exact:true}).waitFor();
   await page.locator('svg[aria-label="체중 변화 그래프"] circle').first().waitFor();
   assert.ok((await page.locator('svg[aria-label="체중 변화 그래프"] title').allTextContents()).some(t=>t.includes('73 kg')));
   assert.equal(await page.locator('svg[aria-label="체지방률 변화 그래프"]').count(),1);assert.equal(await page.locator('svg[aria-label="근육량 변화 그래프"]').count(),1);
  }
  await page.screenshot({path:path.join(out,'yearly-progress.png'),fullPage:true});
  await page.locator('#progress-period').selectOption('weekly');await page.getByRole('heading',{name:'체중 변화',exact:true}).waitFor();
  assert.ok((await page.locator('svg[aria-label="체중 변화 그래프"] title').allTextContents()).some(t=>t.includes('73 kg')));
 });
 assert.deepEqual(errors,[]);
}catch(e){console.error(e);process.exitCode=1;await page.screenshot({path:path.join(out,'progress-failure.png'),fullPage:true})}
finally{await fs.writeFile(path.join(out,'progress-browser-results.json'),JSON.stringify({checks,errors},null,2));await browser.close()}
