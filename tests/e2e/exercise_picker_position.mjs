import {completeSetup} from './onboarding-helper.mjs';
import {createRequire} from 'node:module';
import assert from 'node:assert/strict';
const {chromium}=createRequire(import.meta.url)('playwright');
const browser=await chromium.launch({headless:true,executablePath:process.env.CHROME_PATH});
const page=await browser.newPage({viewport:{width:1365,height:900}});
page.setDefaultTimeout(15000);
const base='http://127.0.0.1:5081';
const click=name=>page.getByRole('button',{name,exact:true}).click();
try{
 const email=`picker-position-${Date.now()}@example.test`,password='HealthTrack123!';
 await page.goto(base+'/#/register');
 for(const [k,v] of Object.entries({name:'운동 순서 검증',email,password,confirm_password:password}))await page.locator(`[name=${k}]`).fill(v);
 await click('회원가입');await page.getByRole('heading',{name:'로그인'}).waitFor();
 await page.locator('[name=email]').fill(email);await page.locator('[name=password]').fill(password);await click('로그인');
 await page.locator('[name=purpose]').first().waitFor();await completeSetup(page);
 await page.goto(base+'/#/exercise');await page.getByRole('heading',{name:'웨이트 트레이닝 기록'}).waitFor();
 assert.equal(await page.locator('#exercise-picker-panel').isVisible(),false);
 await click('+ 운동 기록');await page.getByRole('heading',{name:'어떤 운동을 하셨나요?'}).waitFor();
 assert.equal(await page.locator('#exercise-picker-panel').isVisible(),true);
 const order=await page.evaluate(()=>{const record=[...document.querySelectorAll('.card')].find(x=>x.querySelector('h2')?.textContent==='웨이트 트레이닝 기록');const picker=document.querySelector('#exercise-picker-panel');const analysis=[...document.querySelectorAll('.card')].find(x=>x.querySelector('h2')?.textContent==='종목별 기록 변화');return Boolean(record&&picker&&analysis&&Boolean(record.compareDocumentPosition(picker)&Node.DOCUMENT_POSITION_FOLLOWING)&&Boolean(picker.compareDocumentPosition(analysis)&Node.DOCUMENT_POSITION_FOLLOWING))});
 assert.equal(order,true);
 await page.locator('.exercise-choice').filter({hasText:'벤치프레스'}).first().click();await page.getByRole('dialog').getByRole('button',{name:'운동 저장'}).waitFor();
 console.log('PASS picker order and + 운동 기록 workflow');
}finally{await browser.close()}
