import fs from 'node:fs/promises';
import path from 'node:path';
import {createRequire} from 'node:module';

const require=createRequire(import.meta.url);
const {chromium}=require('playwright');
const root=path.resolve(import.meta.dirname,'../..');
const base=process.env.FRONTEND_URL||'http://127.0.0.1:5081';
const today=new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Seoul',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());
const offset=(day,n)=>{const d=new Date(day+'T12:00:00Z');d.setUTCDate(d.getUTCDate()+n);return d.toISOString().slice(0,10)};
const browser=await chromium.launch({headless:true,...(process.env.CHROME_PATH?{executablePath:process.env.CHROME_PATH}:{})});
const context=await browser.newContext({viewport:{width:1440,height:1000}});
const page=await context.newPage();
page.setDefaultTimeout(8000);
const requests=[];
page.on('request',request=>{if(request.method()==='POST'&&/\/api\/(meal-logs|exercise-logs)$/.test(new URL(request.url()).pathname))requests.push(new URL(request.url()).pathname)});
const checks={};
try{
  const email=`double-submit-${Date.now()}@example.test`;
  const credentials={email,password:'Password123!',name:'중복 제출 검사'};
  const register=await context.request.post(base+'/api/auth/register',{data:credentials});
  if(register.status()!==201)throw new Error('register '+register.status());
  const login=await context.request.post(base+'/api/auth/login',{data:credentials});
  if(login.status()!==200)throw new Error('login '+login.status());
  const token=(await login.json()).access_token;
  const headers={Authorization:'Bearer '+token};
  const setup=[
    ['/api/goals',{goal_type:'diet',target_weight:68,start_date:offset(today,-7),end_date:offset(today,90),weekly_exercise_target:3}],
    ['/api/body-composition',{height:175,weight:74,body_fat_rate:19,muscle_mass:32,age:24,sex:'male',measured_date:today}],
    ['/api/activity',{activity_level:'moderate'}],
  ];
  for(const [route,data] of setup){const response=await context.request.post(base+route,{data,headers});if(response.status()!==201)throw new Error(route+' '+response.status()+' '+await response.text())}
  await page.goto(base+'/#/login');
  await page.evaluate(value=>sessionStorage.setItem('ht_token',value),token);
  await page.reload();
  await page.goto(base+'/#/meals');
  await page.locator('.loading').waitFor({state:'hidden'});
  await page.getByRole('button',{name:'식단 기록',exact:true}).click();
  await page.getByRole('button',{name:'+ 식단 기록',exact:true}).click();
  const meal=page.locator('#meal-form');
  await meal.getByRole('textbox',{name:'음식 검색어'}).fill('김밥');
  await meal.getByRole('button',{name:'검색',exact:true}).click();
  await page.locator('#food-results [data-food]').first().click();
  await meal.locator('[type="submit"]').evaluate(button=>{button.click();button.click()});
  await meal.waitFor({state:'hidden'});
  const mealResponse=await context.request.get(base+'/api/meal-logs?date='+today,{headers});
  checks.meal={post_request_count:requests.filter(x=>x==='/api/meal-logs').length,stored_count:(await mealResponse.json()).logs.length};

  await page.goto(base+'/#/exercise');
  await page.locator('.loading').waitFor({state:'hidden'});
  await page.getByRole('button',{name:'+ 운동 기록',exact:true}).click();
  const exercise=page.locator('#exercise-form');
  await exercise.getByRole('textbox',{name:'운동 검색어'}).fill('스쿼트');
  await exercise.getByRole('button',{name:'검색',exact:true}).click();
  await page.locator('#exercise-results [data-ex]').first().click();
  await exercise.locator('[type="submit"]').evaluate(button=>{button.click();button.click()});
  await exercise.waitFor({state:'hidden'});
  const exerciseResponse=await context.request.get(base+'/api/exercise-logs?date='+today,{headers});
  checks.exercise={post_request_count:requests.filter(x=>x==='/api/exercise-logs').length,stored_count:(await exerciseResponse.json()).logs.length};
  checks.passed=checks.meal.post_request_count===1&&checks.meal.stored_count===1&&checks.exercise.post_request_count===1&&checks.exercise.stored_count===1;
}catch(error){checks.error=error.message;process.exitCode=1}
finally{
  const output=path.join(root,'docs/semester-2/07-testing-and-debugging/evidence/double-submit-browser.json');
  await fs.writeFile(output,JSON.stringify(checks,null,2));
  await browser.close();
}
console.log(JSON.stringify(checks,null,2));
