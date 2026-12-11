import fs from 'node:fs/promises';
import path from 'node:path';
import {spawn} from 'node:child_process';
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';

const require=createRequire(import.meta.url);
const {chromium}=require('playwright');
const root=path.resolve(import.meta.dirname,'../..');
const base='http://127.0.0.1:5082';
const out=path.join(root,'docs/semester-2/system-integration/evidence/demo-completion');
await fs.mkdir(out,{recursive:true});
const server=spawn(path.join(root,'.venv/bin/python'),['tests/e2e/server.py'],{
  cwd:root,env:{...process.env,PYTHONPATH:root,PASSWORD_RESET_DEMO_MODE:'1',HEALTHTRACK_E2E_PORT:'5082'},stdio:['ignore','pipe','pipe']
});
let logs='',resetLink=null;
for(const stream of [server.stdout,server.stderr]) stream.on('data',chunk=>{
  logs+=chunk.toString();
  const match=logs.match(/HealthTrack local demo password reset URL: (http:\/\/\S+)/);
  if(match) resetLink=match[1];
});
const sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms));
const wait=async(predicate,description,timeout=90000)=>{
  const deadline=Date.now()+timeout;
  while(Date.now()<deadline){const value=await predicate();if(value)return value;if(server.exitCode!==null)throw new Error(`${description}: test server exited ${server.exitCode}`);await sleep(100)}
  throw new Error(`${description}: timed out`);
};
const checks=[],pageErrors=[],responses=[];
let browser;
try{
  await wait(async()=>{try{return (await fetch(base+'/health')).ok}catch{return false}},'test server startup');
  browser=await chromium.launch({headless:true,...(process.env.CHROME_PATH?{executablePath:process.env.CHROME_PATH}:{})});
  const page=await browser.newPage({viewport:{width:1440,height:1000}});
  page.setDefaultTimeout(15000);
  page.on('pageerror',error=>pageErrors.push(error.message));
  page.on('response',response=>{if(new URL(response.url()).pathname.startsWith('/api/'))responses.push({method:response.request().method(),path:new URL(response.url()).pathname,status:response.status()})});
  const today=new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Seoul',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());
  const offset=(day,n)=>{const value=new Date(day+'T12:00:00Z');value.setUTCDate(value.getUTCDate()+n);return value.toISOString().slice(0,10)};
  const email=`demo-${Date.now()}@example.test`,password='HealthTrack123!',newPassword='HealthTrack456!';
  const api=async(route,method='GET',body=null,token=null)=>{
    const result=await page.request.fetch(base+'/api'+route,{method,headers:{...(body?{'Content-Type':'application/json'}:{}),...(token?{Authorization:'Bearer '+token}:{})},...(body?{data:body}:{})});
    assert.ok(result.ok(),`${method} ${route}: ${result.status()} ${await result.text()}`);
    return result.json();
  };
  const go=async(route)=>{await page.goto(base+'/#/'+route);await page.locator('.loading').waitFor({state:'hidden'})};
  const check=async(name,fn)=>{await fn();checks.push({name,passed:true});console.log('PASS',name)};
  await api('/auth/register','POST',{email,password,name:'시연 검증'});
  const token=(await api('/auth/login','POST',{email,password})).access_token;
  await api('/goals','POST',{goal_type:'diet',target_weight:68,start_date:offset(today,-20),end_date:offset(today,60),weekly_exercise_target:3},token);
  for(const [day,weight] of [[offset(today,-15),75],[offset(today,-1),74],[today,73.5]]){
    await api('/body-composition','POST',{height:175,weight,body_fat_rate:20,muscle_mass:32,age:24,sex:'male',measured_date:day},token);
  }
  await api('/activity','POST',{activity_level:'moderate'},token);
  const food=(await api('/foods/search?query='+encodeURIComponent('닭가슴살'),'GET',null,token)).items[0];
  assert.ok(food);
  await api('/meal-logs','POST',{food_id:food.food_id,amount:100,meal_type:'lunch',meal_date:today,is_cheat_day:true},token);
  await go('login');
  await page.locator('[name=email]').fill(email);
  await page.locator('[name=password]').fill(password);
  await page.getByRole('button',{name:'로그인',exact:true}).click();
  await page.waitForURL(/#\/(goals|dashboard)$/);await go('dashboard');await page.getByRole('heading',{name:/오늘도 건강한 하루/}).waitFor();
  await check('S08 치트데이 음식 선택지가 화면에 표시됨',async()=>{
    await go('meals');
    const responsePromise=page.waitForResponse(response=>response.url().includes('/api/nutrition/cheat-day/foods')&&response.status()===200);
    await page.getByRole('button',{name:'치트데이',exact:true}).click();
    const response=await (await responsePromise).json();
    assert.ok(response.cheat_day_recorded && response.recommended_foods.length>0);
    await page.getByRole('heading',{name:'치트데이 음식 선택지'}).waitFor();
    await page.getByText(response.recommended_foods[0].food_name,{exact:true}).waitFor();
    await page.screenshot({path:path.join(out,'S08-cheat-foods.png'),fullPage:true});
  });
  await check('S14 최근 30일 체중 및 목표 추이가 화면에 표시됨',async()=>{
    await go('progress');
    const responsePromise=page.waitForResponse(response=>response.url().includes('/api/progress?period=month')&&response.status()===200);
    await page.locator('#progress-period').selectOption('monthly');
    const response=await (await responsePromise).json();
    assert.equal(response.recorded_days,3);
    assert.equal(response.weight_change,-1.5);
    await page.getByRole('heading',{name:'월간 체중 추이'}).waitFor();
    await page.getByRole('img',{name:'목표 달성률 변화 그래프'}).waitFor();
    await page.screenshot({path:path.join(out,'S14-monthly-progress.png'),fullPage:true});
  });
  await check('S13 로컬 콘솔 링크로 비밀번호 재설정 후 로그인',async()=>{
    await go('forgot');
    await page.locator('[name=email]').fill(email);
    await page.getByRole('button',{name:'재설정 링크 요청'}).click();
    await wait(()=>resetLink,'console reset URL',15000);
    await page.getByText('서버 터미널에 재설정 링크가 출력됩니다.',{exact:false}).waitFor();
    await page.goto(resetLink);
    await page.getByRole('heading',{name:'새 비밀번호 설정'}).waitFor();
    await page.locator('[name=new_password]').fill(newPassword);
    await page.locator('[name=confirm_password]').fill(newPassword);
    await page.getByRole('button',{name:'비밀번호 재설정'}).click();
    await page.getByRole('heading',{name:'로그인'}).waitFor();
    await page.locator('[name=email]').fill(email);
    await page.locator('[name=password]').fill(newPassword);
    await page.getByRole('button',{name:'로그인',exact:true}).click();
    await page.waitForURL(/#\/(goals|dashboard)$/);await go('dashboard');await page.getByRole('heading',{name:/오늘도 건강한 하루/}).waitFor();
    await page.screenshot({path:path.join(out,'S13-reset-login.png'),fullPage:true});
  });
  assert.deepEqual(pageErrors,[]);
}catch(error){console.error(error);checks.push({name:'시연 흐름',passed:false,error:error.message});process.exitCode=1}
finally{
  await fs.writeFile(path.join(out,'browser-results.json'),JSON.stringify({executed_at:new Date().toISOString(),checks,page_errors:pageErrors},null,2));
  await fs.writeFile(path.join(out,'browser-http-status.json'),JSON.stringify(responses,null,2));
  if(browser)await browser.close();
  server.kill('SIGTERM');
}
