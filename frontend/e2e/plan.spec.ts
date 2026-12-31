import {expect, test, type Page} from '@playwright/test'
import {catalog,enableMockChat,full,ids} from './catalog'

const button=(page:Page,name:string)=>page.getByRole('button',{name,exact:true})
const stops=(page:Page)=>page.locator('.trip .stop')
const visit=(page:Page)=>page.locator('nav button').filter({hasText:'本次参观'}).click()
async function plan(page:Page,request:string,adjust=false){
  await page.getByLabel('导览需求').fill(request)
  await button(page,adjust?'预览调整':'生成计划').click()
}
async function visitHoumuwu(page:Page){
  await button(page,'关闭').click()
  await page.locator('[data-artifact="'+ids.houmuwu+'"] .card-link').click()
  await page.locator('.reader button[aria-label="关闭"]').click()
  await button(page,'帮我规划').click()
}

test.beforeEach(async({page})=>{
  await page.goto('/')
  await button(page,'帮我规划').click()
})

for(const opened of [false,true]){
  test('modifiers keep the scope of history, first stops and exclusions, archive opened: '+opened,async({page})=>{
    if(opened)await visitHoumuwu(page)
    const cases:[string,string,string[],string[]][]=[
      ['别再带我去看后母戊鼎','',[],['后母戊鼎']],
      ['别再去看后母戊鼎','',[],['后母戊鼎']],
      ['后母戊鼎和四羊方尊都别带我去了','',[],['后母戊鼎','四羊方尊']],
      ['后母戊鼎和四羊方尊都别去了','',[],['后母戊鼎','四羊方尊']],
      ['后母戊鼎之前就看过了','',['后母戊鼎'],[]],
      ['后母戊鼎之前看过了','',['后母戊鼎'],[]],
      ['这件玉龙我们上次就已经看过了，下一站带我们去看四羊方尊',ids.siyang,['玉龙'],[]],
      ['鹰形陶鼎和玉龙都别再带我们去看了吧，先带我去看看四羊方尊',ids.siyang,[],['鹰形陶鼎','玉龙']],
      ['请不要再带着我去参观这件后母戊鼎了','',[],['后母戊鼎']],
      ['后母戊鼎我刚看完','',['后母戊鼎'],[]],
      ['后母戊鼎我刚刚看完','',['后母戊鼎'],[]],
      ['后母戊鼎和四羊方尊都不要再去看了','',[],['后母戊鼎','四羊方尊']],
      ['后母戊鼎和四羊方尊都不要再看了','',[],['后母戊鼎','四羊方尊']],
      ['这件玉龙我刚去参观过，下一站去看看那尊四羊方尊',ids.siyang,['玉龙'],[]],
      ['鹰形陶鼎和后母戊鼎都别再去了解了，先去看一看玉龙',ids.dragon,[],['鹰形陶鼎','后母戊鼎']],
      ['我已经看过了后母戊鼎','',['后母戊鼎'],[]],
      ['我已经看过了这件后母戊鼎','',['后母戊鼎'],[]],
      ['刚才看完了这尊后母戊鼎','',['后母戊鼎'],[]],
      ['第一站想看后母戊鼎',ids.houmuwu,[],[]],
      ['下一站我想去了解一下那件玉龙',ids.dragon,[],[]],
      ['后母戊鼎和四羊方尊别再推荐给我了','',[],['后母戊鼎','四羊方尊']],
      ['我已经看过这件后母戊鼎和那尊四羊方尊，下一站想看这件玉龙',ids.dragon,['后母戊鼎','四羊方尊'],[]],
      ['这件鹰形陶鼎和那件玉龙我刚才都已经看完了','',['鹰形陶鼎','玉龙'],[]],
      ['别再给我推荐这件后母戊鼎和那件玉龙了','',[],['后母戊鼎','玉龙']],
      ['后母戊鼎和四羊方尊这两件都不要再给我安排了','',[],['后母戊鼎','四羊方尊']],
    ]
    for(const [wording,first,seen,excluded] of cases){
      await plan(page,'10分钟，'+wording)
      await expect(page.locator('.itinerary-heading').or(page.getByRole('alert'))).toBeVisible()
      const names=await stops(page).locator('strong').allTextContents()
      expect.soft(names.length,wording).toBe(3)
      expect.soft(await page.getByLabel('首站').inputValue(),wording).toBe(first)
      if(first)expect.soft(await stops(page).locator('strong').evaluateAll(items=>items[0]?.id),wording).toBe('stop-'+first)
      const preview=await page.locator('.trip').innerText()
      if(seen.length)expect.soft(preview,wording).toContain('你已看过'+seen.join('、'))
      else expect.soft(preview,wording).not.toContain('你已看过')
      for(const name of [...seen,...excluded])expect.soft(names,wording).not.toContain(name)
    }
  })

  for(const [query,minutes] of [['我已经看了后母戊鼎，只剩15分钟',15],['10分钟，后母戊鼎别再看了',10]] as const){
    test('exclude a named stop: '+query+', archive opened: '+opened,async({page})=>{
      if(opened)await visitHoumuwu(page)
      await plan(page,query)
      await expect(stops(page)).toHaveCount(Math.ceil(minutes/4))
      await expect(stops(page).filter({hasText:'后母戊鼎'})).toHaveCount(0)
      await expect(page.locator('.itinerary-heading')).toContainText(minutes+' 分钟')
      await expect(page.getByLabel('首站')).toHaveValue('')
      await button(page,'确认计划').click()
      await expect(page.locator('.footprints button')).toHaveCount(opened?1:0)
      await button(page,'调整计划').click()
      await plan(page,'只剩五分钟',true)
      await expect(stops(page)).toHaveCount(2)
      await expect(stops(page).filter({hasText:'后母戊鼎'})).toHaveCount(0)
    })
  }

  test('reported visits are excluded without becoming a first stop, archive opened: '+opened,async({page})=>{
    if(opened)await visitHoumuwu(page)
    await plan(page,'我只有半小时，喜欢青铜器，刚才已经看过后母戊鼎了，接下来带我看几件有意思的，别讲得太专业。')
    await expect(stops(page).first().locator('strong')).toHaveText('四羊方尊')
    await expect(stops(page).filter({hasText:'后母戊鼎'})).toHaveCount(0)
    await expect(page.locator('.itinerary-heading')).toContainText('30 分钟')
    await expect(page.locator('.trip')).toContainText('普通游客')
    await button(page,'确认计划').click()
    await page.reload()
    await expect(page.locator('article')).toHaveCount(catalog.length)
    await visit(page)
    await expect(page.locator('.footprints button')).toHaveCount(opened?1:0)
    await expect(page.locator('.stop-art img').first()).toHaveAttribute('src',/^\/api\/previews\/gallery\//)
    if(opened)await expect(page.locator('.footprints img')).toHaveAttribute('src',/^\/api\/previews\/gallery\//)
    await button(page,'调整计划').click()
    await plan(page,'只剩四分钟',true)
    await expect(stops(page).locator('strong')).toHaveText(['四羊方尊'])
  })
}

test('the remaining budget overrides a past plan, but an alternative duration needs clarification',async({page})=>{
  await plan(page,'原本计划参观一小时，现在只剩十五分钟，优先看青铜器')
  await expect(page.locator('.itinerary-heading')).toContainText('15 分钟')
  await plan(page,'计划一小时，中途只剩十五分钟，优先看青铜器')
  await expect(page.locator('.itinerary-heading')).toContainText('15 分钟')
  await expect(stops(page)).toHaveCount(4)
  await expect(stops(page).locator('.stop-title .muted')).toHaveText(['3 分钟','4 分钟','4 分钟','4 分钟'])
  await button(page,'确认计划').click()
  await button(page,'调整计划').click()
  await plan(page,'原来十五分钟，现在还剩5分还是20分',true)
  await expect(page.getByRole('alert')).toContainText('时间条件冲突')
  await page.getByLabel('自定义分钟').fill('2')
  await button(page,'预览调整').click()
  await expect(stops(page)).toHaveCount(1)
  await button(page,'保留原计划').click()
  await expect(page.locator('.itinerary-heading')).toContainText('15 分钟')
})

test('preferences rank, alternatives widen, and only explicit directions select a first stop',async({page})=>{
  await plan(page,'30分钟优先看新石器时代的玉器')
  await expect(stops(page).first().locator('strong')).toHaveText('玉龙')
  await expect(stops(page).filter({hasText:'陶器'}).first()).toBeVisible()
  await plan(page,'只看青铜器或者玉器，别再看后母戊鼎，下一站看玉龙')
  await expect(stops(page).first().locator('strong')).toHaveText('玉龙')
  await expect(stops(page).filter({hasText:'后母戊鼎'})).toHaveCount(0)
  await expect(stops(page).filter({hasText:'四羊方尊'})).toHaveCount(1)
  await expect(stops(page).filter({hasText:'陶器'})).toHaveCount(0)
  await plan(page,'刚才看过四羊方尊，下一站去看后母戊鼎')
  await expect(stops(page).first().locator('strong')).toHaveText('后母戊鼎')
  await expect(stops(page).filter({hasText:'四羊方尊'})).toHaveCount(0)
  await plan(page,'五分钟，想看玉龙')
  await expect(page.getByLabel('首站')).toHaveValue('')
  await expect(stops(page).locator('strong')).toHaveText(['玉龙'])
})

test('a destination to learn about is not a completed visit',async({page})=>{
  for(const [query,name,id] of [
    ['下一站去了解后母戊鼎','后母戊鼎',ids.houmuwu],
    ['先去了解玉龙','玉龙',ids.dragon],
    ['刚刚看过后母戊鼎，下一站去了解四羊方尊','四羊方尊',ids.siyang],
  ]){
    await plan(page,'10分钟，'+query)
    await expect(page.getByLabel('首站')).toHaveValue(id)
    await expect(stops(page).first().locator('strong')).toHaveText(name)
    await expect(page.locator('.trip')).not.toContainText('你已看过'+name)
  }
})

for(const [request,excluded] of [
  ['后母戊鼎和四羊方尊都别再看了',[ids.houmuwu,ids.siyang]],
  ['后母戊鼎不要再看了',[ids.houmuwu]],
  ['鹰形陶鼎、玉龙和说唱俑都不要再安排了，下一站看后母戊鼎',[ids.eagle,ids.dragon,ids.drum]],
  ['别再看后母戊鼎与四羊方尊，下一站看鹰形陶鼎',[ids.houmuwu,ids.siyang]],
  ['鹰形陶鼎和后母戊鼎都看过了，下一站看玉龙',[ids.eagle,ids.houmuwu]],
] as const){
  test('scope of coordinated exclusions and history: '+request,async({page})=>{
    await plan(page,'10分钟，'+request)
    await expect(stops(page)).toHaveCount(3)
    const options=await page.getByLabel('首站').locator('option').evaluateAll(rows=>rows.map(o=>o.getAttribute('value')))
    for(const id of excluded)expect(options).not.toContain(id)
    if(request.includes('下一站看'))await expect(stops(page).first().locator('strong')).toHaveText(request.split('下一站看')[1])
    if(!request.includes('看过'))await expect(page.locator('.trip')).not.toContainText('你已看过')
  })
}

test('correcting a reported visit affects just the requested object and only after confirmation',async({page})=>{
  await plan(page,'10分钟，已看过后母戊鼎和玉龙')
  await button(page,'确认计划').click()
  await button(page,'调整计划').click()
  await plan(page,'下一站看后母戊鼎',true)
  await expect(stops(page).first().locator('strong')).toHaveText('后母戊鼎')
  await expect(page.locator('.trip')).toContainText('你已看过玉龙')
  await button(page,'保留原计划').click()
  await expect(page.locator('.trip')).toContainText('你已看过后母戊鼎、玉龙')
  await button(page,'调整计划').click()
  await plan(page,'刚才说错了，后母戊鼎还没看过，下一站看后母戊鼎',true)
  await button(page,'确认计划').click()
  await page.reload()
  await expect(page.locator('article')).toHaveCount(catalog.length)
  await visit(page)
  await expect(stops(page).first().locator('strong')).toHaveText('后母戊鼎')
  await expect(page.locator('.trip')).toContainText('你已看过玉龙')
  await expect(page.locator('.footprints button')).toHaveCount(0)
})

test('a named destination may reopen a footprint but cannot undo explicit completion or skipping',async({page})=>{
  await visitHoumuwu(page)
  await plan(page,'10分钟，下一站看后母戊鼎')
  await expect(stops(page).first().locator('strong')).toHaveText('后母戊鼎')
  await button(page,'确认计划').click()
  await stops(page).first().getByText('已看完').click()
  const skipped=await stops(page).first().locator('strong').innerText()
  await stops(page).first().getByText('跳过').click()
  await button(page,'调整计划').click()
  for(const name of ['后母戊鼎',skipped]){
    await plan(page,'下一站看'+name,true)
    await expect(page.getByRole('alert')).toContainText(name)
    await expect(stops(page)).toHaveCount(0)
  }
})

test('compound era and category queries agree across planning and search',async({page,request})=>{
  const examples:[string,number][]=[['东汉时期陶俑',1],['汉陶俑',1],['唐三彩载乐骆驼',1],
    ['商周青铜器',full?7:2],['商周 青铜器',full?7:2],['商周青铜',full?7:2],['商周 铜器',full?7:2],['新石器时代陶器',full?5:2]]
  if(full)examples.push(['战国青铜器',3],['战国时期的青铜器',3],['战国青铜',3],['战国 青铜',3],['宋瓷器',1])
  for(const [query,n] of examples){
    const rows=await (await request.get('/api/artifacts',{params:{q:query}})).json()
    expect(rows.length,query).toBe(n)
    await plan(page,'40分钟只看'+query)
    await expect(stops(page)).toHaveCount(n)
    const planned=await stops(page).locator('strong').evaluateAll(items=>items.map(i=>i.id.slice(5)))
    expect(planned.sort(),query).toEqual(rows.map((r:{id:string})=>r.id).sort())
  }
})

test('bronze describes material when paired with a category or an artifact name',async({page,request})=>{
  const expected=full?['nmc-247861']:[]
  const queries=['春秋 兵器','青铜 兵器','青铜兵器','春秋 兵器 青铜']
  for(const left of ['',' '])for(const right of ['',' '])for(const subject of ['兵器','吴王夫差青铜剑']){
    queries.push('春秋'+left+'青铜'+right+subject)
  }
  for(const query of queries){
    const rows=await (await request.get('/api/artifacts',{params:{q:query}})).json()
    expect.soft(rows.map((r:{id:string})=>r.id),query).toEqual(expected)
    await plan(page,'10分钟只看'+query)
    await expect(page.locator('.itinerary-heading').or(page.getByRole('alert'))).toBeVisible()
    expect.soft(await stops(page).locator('strong').evaluateAll(items=>items.map(i=>i.id.slice(5))),query).toEqual(expected)
  }
  await plan(page,'10分钟只看春秋青铜器')
  await expect(stops(page)).toHaveCount(0)
})

test('dynasty families match the same artifacts in search and planning',async({page,request})=>{
  const examples=[['汉代陶俑','击鼓说唱俑']]
  if(full)examples.push(['宋代','青白釉带温碗瓷酒注'],['晋代','青瓷香熏'])
  for(const [topic,expected] of examples){
    await plan(page,'5分钟只看'+topic)
    await expect(stops(page).locator('strong')).toHaveText([expected])
    const rows=await (await request.get('/api/artifacts',{params:{q:topic}})).json()
    expect(rows.map((c:{name:string})=>c.name)).toEqual([expected])
  }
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

test('lack of familiarity is not a negative preference',async({page})=>{
  for(const wording of ['我不了解青铜器','我不太了解青铜器','我不想了解青铜器']){
    await plan(page,'5分钟，'+wording)
    await expect(stops(page)).toHaveCount(2)
    expect.soft(await stops(page).filter({hasText:'青铜器'}).count(),wording).toBe(wording.includes('不想')?0:2)
  }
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

test('manual corrections still work offline and after a broken model reply',async({page})=>{
  let calls=0
  await page.route('**/api/tour-intent',route=>{
    calls++
    return route.fulfill({contentType:'application/json',body:'not JSON'})
  })
  for(const enabled of [false,true]){
    if(enabled){
      await enableMockChat(page)
      await page.reload()
      await button(page,'帮我规划').click()
    }
    await plan(page,'5分钟想看古人怎么庆祝丰收')
    await expect(page.getByRole('alert')).toContainText(enabled?'请手动选择':'请从下方选择')
    await page.getByLabel('主题',{exact:true}).selectOption('陶器')
    await button(page,'生成计划').click()
    await expect(stops(page).filter({hasText:'陶器'})).toHaveCount(2)
    await expect(page.locator('.itinerary-heading')).toContainText('5 分钟')
    expect(calls).toBe(enabled?1:0)
  }
})

test('excluding a first stop keeps it eligible later without reporting it as visited',async({page})=>{
  for(const wording of ['别先看后母戊鼎','别先看看后母戊鼎','别先去看一看后母戊鼎','别再先看后母戊鼎','后母戊鼎别先看','第一站不要看后母戊鼎','第一站不想看这件后母戊鼎']){
    await plan(page,'15分钟，'+wording)
    const titles=stops(page).locator('strong')
    await expect(titles).toHaveCount(4)
    expect((await titles.allTextContents()).slice(1)).toContain('后母戊鼎')
    await expect(page.getByLabel('首站')).toHaveValue('')
    await expect(page.locator('.trip')).not.toContainText('你已看过')
  }
})
