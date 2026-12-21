import {expect, test, type Page} from '@playwright/test'
import {catalog,enableMockChat,full,ids} from './catalog'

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

test('Jin dynasty is independent of gold as a material',async({page})=>{
  await plan(page,'5分钟只看金代')
  if(full){
    await expect(stops(page).locator('strong')).toHaveText(['双鱼纹青铜镜'])
    await plan(page,'30分钟只看黄金，不看金代')
    await expect(stops(page).filter({hasText:'马头鹿角形金步摇'})).toHaveCount(1)
    await expect(stops(page).filter({hasText:'狼噬牛纹金牌饰'})).toHaveCount(1)
    await expect(stops(page).filter({hasText:'双鱼纹青铜镜'})).toHaveCount(0)
  }else{
    await expect(page.getByRole('alert')).toContainText('放宽筛选')
    await expect(stops(page)).toHaveCount(0)
  }
})

test('a compound material remains a single condition through selection and reload',async({page})=>{
  const material='金、珍珠、宝石、翠羽、漆竹、丝帛'
  const crown=['孝端皇后九龙九凤冠']
  await page.getByLabel('主题',{exact:true}).selectOption(material)
  await button(page,'生成计划').click()
  await expect(stops(page).locator('strong')).toHaveText(crown)
  await plan(page,'5分钟只看明代的'+material)
  await expect(stops(page).locator('strong')).toHaveText(crown)
  await button(page,'确认计划').click()
  await page.reload()
  await visit(page)
  await button(page,'调整计划').click()
  await plan(page,'只剩3分钟',true)
  await expect(stops(page).locator('strong')).toHaveText(crown)
  await expect(page.locator('.trip .section-name')).toContainText('明代、'+material)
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
  await expect(stops(page)).toHaveCount(3)
  await expect(stops(page).filter({hasText:/青铜器|玉器/})).toHaveCount(0)
  await page.getByLabel('主题',{exact:true}).selectOption('青铜器')
  await button(page,'预览调整').click()
  await expect(stops(page).filter({hasText:'青铜器'})).toHaveCount(Math.min(3,catalog.filter(c=>c.category==='青铜器').length))
})

test('positive and negative topics have separate scope and report contradictory requirements',async({page})=>{
  for(const request of ['只看非青铜器','我不太想看青铜器','10分钟别给我推荐青铜器']){
    await plan(page,request)
    await expect(stops(page)).toHaveCount(3)
    await expect(stops(page).filter({hasText:'青铜器'})).toHaveCount(0)
  }
  await plan(page,'5分钟非常喜欢青铜器')
  await expect(stops(page).filter({hasText:'青铜器'})).toHaveCount(2)
  await plan(page,'5分钟只看陶俑，不要东汉的')
  await expect(stops(page).first().locator('strong')).toHaveText('三彩釉陶载乐骆驼')
  await expect(stops(page).filter({hasText:'东汉'})).toHaveCount(0)
  await plan(page,'3分钟排除青铜器，只看玉器')
  await expect(stops(page).locator('strong')).toHaveText(['玉龙'])
  await plan(page,'5分钟看汉代陶俑')
  await expect(stops(page).locator('strong')).toHaveText(['击鼓说唱俑'])
  await plan(page,'想看汉代陶俑，不看东汉')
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
  await page.getByLabel('首站').selectOption(ids.houmuwu)
  await button(page,'生成计划').click()
  await expect(stops(page).first()).toContainText('后母戊鼎')
  await plan(page,'0分钟看青铜器，四羊方尊先看')
  await button(page,'5 分钟').click()
  await page.getByLabel('主题',{exact:true}).selectOption('陶器')
  await button(page,'生成计划').click()
  await expect(stops(page).filter({hasText:'陶器'})).toHaveCount(2)
})

test('keep the last opened unfinished stop, including after refresh',async({page})=>{
  await plan(page,'十分钟看青铜器，四羊方尊先看')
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
  await expect(stops(page).locator('strong')).toHaveText(['后母戊鼎'])
  await plan(page,'3分钟只看陶器',true)
  await expect(page.getByRole('alert')).toContainText('后母戊鼎')
  await page.getByRole('checkbox',{name:/保留正在看/}).uncheck()
  await button(page,'预览调整').click()
  await expect(stops(page).first()).toContainText('陶器')
})

test('replaced stops can be selected again and only explicit skips persist',async({page})=>{
  await plan(page,'五分钟看新石器时代，鹰形陶鼎先看')
  await button(page,'确认计划').click()
  await expect(stops(page).first()).toContainText('鹰形陶鼎')
  await stops(page).first().getByText('换一件').click()
  await expect(stops(page).filter({hasText:'鹰形陶鼎'})).toHaveCount(0)
  const skipped=await stops(page).last().locator('strong').innerText()
  await stops(page).last().getByText('跳过').click()
  await button(page,'调整计划').click()
  const first=page.getByLabel('首站')
  expect(await first.locator('option').allTextContents()).not.toContain(skipped)
  await first.selectOption(ids.eagle)
  await button(page,'预览调整').click()
  await expect(stops(page).first()).toContainText('鹰形陶鼎')
})

test('complex descriptions can fill missing fields without replacing an explicit budget',async({page})=>{
  await enableMockChat(page)
  await page.route('**/api/tour-intent',route=>route.fulfill({json:{theme:'陶俑',first:ids.drum,minutes:30}}))
  await page.reload()
  await button(page,'帮我规划').click()
  await plan(page,'5分钟想看古人怎么庆祝丰收')
  await expect(stops(page).first()).toContainText('击鼓说唱俑')
  await expect(page.locator('.trip .section-name')).toContainText('还剩 5 分钟')
})
