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

 await check('운동 추천 후보 기록과 진행도 부위별 합계 동기화',async()=>{
  await go('exercise');await page.locator('.muscle-balance-item').first().waitFor();
  assert.equal(await page.locator('.muscle-balance-item').count(),6);
  await page.locator('[data-volume-group="chest"]').first().click();
  const d=page.getByRole('dialog');await d.locator('[name=sets]').fill('3');await d.locator('[name=weight]').fill('40');await d.getByRole('button',{name:'운동 저장',exact:true}).click();
  await page.locator('.record-row').first().waitFor();
  await page.waitForFunction(()=>document.querySelector('.muscle-balance-item .muscle-set-total strong')?.textContent==='3');
  assert.ok((await page.locator('.muscle-balance-item').first().innerText()).includes('1,200'));
  await page.screenshot({path:path.join(out,'muscle-balance-exercise.png'),fullPage:true});
  await go('progress');await click('운동');await page.locator('.muscle-balance-item').first().waitFor();
  assert.equal(await page.locator('.muscle-balance-item .muscle-set-total strong').first().innerText(),'3');
  await page.screenshot({path:path.join(out,'muscle-balance-progress.png'),fullPage:true});
  await page.setViewportSize({width:390,height:844});assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
 });
 assert.deepEqual(errors,[]);
}catch(e){console.error(e);process.exitCode=1;await page.screenshot({path:path.join(out,'muscle-balance-failure.png'),fullPage:true})}
finally{await fs.writeFile(path.join(out,'muscle-balance-browser.json'),JSON.stringify({checks,errors},null,2));await browser.close()}
