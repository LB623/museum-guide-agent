import {expect, test, type Page} from '@playwright/test'

const button=(page:Page,name:string)=>page.getByRole('button',{name,exact:true})
const stops=(page:Page)=>page.locator('.trip .stop')
const visit=(page:Page)=>page.locator('nav button').filter({hasText:'本次参观'}).click()
async function plan(page:Page,request:string,adjust=false){
  await page.getByLabel('导览需求').fill(request)
  await button(page,adjust?'预览调整':'生成计划').click()
}

test.beforeEach(async({page})=>{
  await page.goto('/')
  await button(page,'帮我规划').click()
})

test('negative preferences are shown, kept across time adjustments and editable offline',async({page})=>{
  await page.context().setOffline(true)
  await plan(page,'10分钟，不想看青铜器')
  await expect(stops(page)).toHaveCount(3)
  await expect(stops(page).filter({hasText:'青铜器'})).toHaveCount(0)
  await expect(page.locator('.trip .section-name')).toContainText('排除青铜器')
  await button(page,'确认计划').click()
  await button(page,'调整计划').click()
  await plan(page,'只剩五分钟',true)
  await expect(stops(page)).toHaveCount(2)
  await expect(stops(page).filter({hasText:'青铜器'})).toHaveCount(0)
  await button(page,'保留原计划').click()
  await expect(stops(page)).toHaveCount(3)
  await page.context().setOffline(false)
  await page.reload()
  await visit(page)
  await button(page,'调整计划').click()
  await plan(page,'除了青铜器和玉器，其他都可以',true)
  await expect(stops(page).filter({hasText:'陶器'})).toHaveCount(3)
  await page.getByLabel('主题',{exact:true}).selectOption('青铜器')
  await button(page,'预览调整').click()
  await expect(stops(page).filter({hasText:'青铜器'})).toHaveCount(3)
})

test('positive and negative topics have separate scope and report contradictory requirements',async({page})=>{
  for(const request of ['只看非青铜器','我不太想看青铜器','10分钟别给我推荐青铜器']){
    await plan(page,request)
    await expect(stops(page)).toHaveCount(3)
    await expect(stops(page).filter({hasText:'青铜器'})).toHaveCount(0)
  }
  await plan(page,'非常喜欢青铜器')
  await expect(stops(page).filter({hasText:'青铜器'})).toHaveCount(3)
  await plan(page,'5分钟只看青铜器，不要商代的')
  await expect(stops(page).locator('strong')).toHaveText(['大盂鼎'])
  await plan(page,'排除青铜器，只看玉器')
  await expect(stops(page).locator('strong')).toHaveText(['玉龙'])
  await plan(page,'5分钟看汉代')
  await expect(stops(page).locator('strong')).toHaveText(['击鼓说唱俑'])
  await plan(page,'想看汉代，不看东汉')
  await expect(page.getByRole('alert')).toContainText('无法同时满足')
  await plan(page,'只看唐代青铜器')
  await expect(page.getByRole('alert')).toContainText('青铜器')
  await expect(stops(page)).toHaveCount(0)
  await plan(page,'只看青铜器，不看青铜器')
  await expect(page.getByRole('alert')).toContainText('无法同时满足')
  await expect(stops(page)).toHaveCount(0)
})

test('normalize whole, half and combined hours and compare durations by minutes',async({page})=>{
  for(const [request,minutes] of [
    ['一小时',60],['1小时30分钟',90],['半小时',30],['一个半小时',90],
    ['两小时十五分',135],['1.5小时',90],['十分钟还是10分钟',10],['1 hour 30 min',90],
    ['one hour and thirty minutes',90],['half an hour',30],['twenty-five minutes',25],
  ] as const){
    await plan(page,request)
    await expect(page.getByLabel('自定义分钟')).toHaveValue(String(minutes))
    await expect(page.locator('.trip .section-name')).toContainText('还剩 '+minutes+' 分钟')
  }
  await plan(page,'5分还是20分')
  await expect(page.getByRole('alert')).toContainText('时间条件冲突')
  await expect(stops(page)).toHaveCount(0)
  for(const invalid of ['-10分钟','负一小时','0小时','1.5分钟']){
    await plan(page,invalid)
    await expect(page.getByRole('alert')).toContainText('大于 0')
  }
})

test('manual corrections win over invalid text without losing other parsed fields',async({page})=>{
  await plan(page,'0分钟看青铜器')
  await expect(page.getByRole('alert')).toContainText('大于 0')
  await button(page,'5 分钟').click()
  await button(page,'生成计划').click()
  await expect(page.locator('.trip .section-name')).toContainText('还剩 5 分钟')
  await expect(stops(page).filter({hasText:'青铜器'})).toHaveCount(2)
  await plan(page,'0分钟看青铜器，四羊方尊先看')
  await page.getByLabel('自定义分钟').fill('8')
  await page.getByLabel('首站').selectOption('nmc-dayu')
  await button(page,'生成计划').click()
  await expect(stops(page).first()).toContainText('大盂鼎')
  await plan(page,'0分钟看青铜器，四羊方尊先看')
  await button(page,'5 分钟').click()
  await page.getByLabel('主题',{exact:true}).selectOption('陶器')
  await button(page,'生成计划').click()
  await expect(stops(page).filter({hasText:'陶器'})).toHaveCount(2)
})

test('keep the last opened unfinished stop, including after refresh',async({page})=>{
  await plan(page,'十分钟看青铜器')
  await button(page,'确认计划').click()
  for(const i of [0,1]){
    await stops(page).nth(i).getByText('查看档案').click()
    await page.locator('.reader .actions').getByText('本次参观').click()
  }
  await page.reload()
  await visit(page)
  await button(page,'调整计划').click()
  await expect(page.getByRole('checkbox',{name:/保留正在看/})).toBeChecked()
  await plan(page,'只剩三分钟',true)
  await expect(stops(page).locator('strong')).toHaveText(['大盂鼎'])
  await plan(page,'3分钟只看陶器',true)
  await expect(page.getByRole('alert')).toContainText('大盂鼎')
  await page.getByRole('checkbox',{name:/保留正在看/}).uncheck()
  await button(page,'预览调整').click()
  await expect(stops(page).first()).toContainText('陶器')
})

test('replaced stops can be selected again and only explicit skips persist',async({page})=>{
  await plan(page,'五分钟看青铜器')
  await button(page,'确认计划').click()
  await stops(page).first().getByText('换一件').click()
  await expect(stops(page).filter({hasText:'四羊方尊'})).toHaveCount(0)
  await stops(page).last().getByText('跳过').click()
  await button(page,'调整计划').click()
  const first=page.getByLabel('首站')
  await expect(first.locator('option[value="nmc-dayu"]')).toHaveCount(0)
  await first.selectOption('nmc-siyang')
  await button(page,'预览调整').click()
  await expect(stops(page).first()).toContainText('四羊方尊')
})

test('complex descriptions can fill missing fields without replacing an explicit budget',async({page})=>{
  await page.route('**/api/status',async route=>{
    const status=await (await route.fetch()).json()
    status.configured.chat=true
    await route.fulfill({json:status})
  })
  await page.route('**/api/tour-intent',route=>route.fulfill({json:{theme:'表演',first:'nmc-drum',minutes:30}}))
  await page.reload()
  await button(page,'帮我规划').click()
  await plan(page,'5分钟想看古人怎么庆祝丰收')
  await expect(stops(page).first()).toContainText('击鼓说唱俑')
  await expect(page.locator('.trip .section-name')).toContainText('还剩 5 分钟')
})
