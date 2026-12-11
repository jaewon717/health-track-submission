export async function completeSetup(page,{purpose='diet',days='3',food=false}={}){
 const next=async()=>{await page.getByRole('button',{name:'다음',exact:true}).click();};
 await page.locator(`[name=purpose][value=${purpose}]`).check();await next();
 await page.locator('[name=experience][value=beginner]').check();await next();
 await page.locator('[name=equipment][value=gym]').check();await next();
 await page.locator(`[name=days][value="${days}"]`).check();await next();
 await page.locator('[name=minutes][value="60"]').check();await next();
 await page.locator('#no-pain').check();await next();
 for(const [key,value] of Object.entries({height:175,weight:74,age:24,body_fat_rate:19,muscle_mass:32}))await page.locator(`[name=${key}]`).fill(String(value));
 await page.locator('[name=sex]').selectOption('male');await next();
 await page.locator('[name=activity_level][value=moderate]').check();await next();
 await page.locator('[name=target_weight]').fill('68');await next();
 if(food){await page.locator('#setup-food-query').fill('바나나');await page.locator('.setup-food-result').first().waitFor();await page.locator('#setup-food-query').press('Enter');await page.locator('#setup-food-type').selectOption('A');await page.locator('#setup-food-query').fill('우유');await page.locator('#setup-food-query').press('Enter');}
 await next();await page.locator('[name=meal_pattern][value=three_meals]').check();await next();
 await page.getByRole('button',{name:'설정 완료하고 시작하기'}).click();
 await page.getByRole('heading',{name:/오늘도 건강한 하루/}).waitFor();
}
