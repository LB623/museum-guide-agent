import {expect,test,type Page} from '@playwright/test'
import {count,ids} from './catalog'

const button=(p:Page,name:string)=>p.getByRole('button',{name,exact:true})
const open=(p:Page,id:string)=>p.locator('[data-artifact="'+id+'"] .card-link').click()
const visit=(p:Page)=>p.locator('nav button').filter({hasText:'本次参观'}).click()
const closeArchive=(p:Page)=>p.locator('.reader button[aria-label="关闭"]').click()
async function askPrevious(p:Page){
  await p.getByLabel('向讲解员提问').fill('它和我刚才看的那件有什么区别？')
  await button(p,'发送').click()
}

test('previous means the last distinct archive, even after revisiting and reloading',async({page:p})=>{
  const chats:string[]=[]
  p.on('request',r=>{if(r.url().endsWith('/api/chat'))chats.push(r.url())})
  await p.goto('/')
  for(const id of [ids.siyang,ids.houmuwu,ids.siyang]){
    await open(p,id)
    await closeArchive(p)
  }
  await p.reload()
  await open(p,ids.eagle)
  await askPrevious(p)
  await expect(button(p,'对比四羊方尊')).toBeVisible()
  await button(p,'对比四羊方尊').click()
  await expect(p.locator('.matrix .object span')).toHaveText(['鹰形陶鼎','四羊青铜方尊'])
  expect(chats).toEqual([])
  await p.locator('.work-dialog button[aria-label="关闭"]').click()
  await closeArchive(p)
  await visit(p)
  await expect(p.locator('.footprints button')).toHaveText(['四羊方尊','后母戊鼎','鹰形陶鼎'])
  await button(p,'开始新参观').click()
  await button(p,'确认开始新参观').click()
  await open(p,ids.houmuwu)
  await askPrevious(p)
  await expect(p.locator('.reader')).toContainText('还没有上一件')
  expect(chats).toEqual([])
})

for(const delayed of ['artifacts','status','failed catalog','artifacts after recognition']){
  test('catalog validation preserves visits when delaying '+delayed,async({page:p,request})=>{
    const {version,mode}=await (await request.get('/api/status')).json()
    const key='tour-'+version+'-'+mode
    const old={
      seen:[ids.siyang,'retired'],current:ids.siyang,compare:[ids.eagle],
      plan:{theme:'新石器时代、陶器',budget:15,stops:[ids.houmuwu,ids.eagle,ids.basin,ids.drum].map((id,i)=>({id,minutes:i?4:3}))}
    }
    await p.addInitScript(({key,old})=>sessionStorage.setItem(key,JSON.stringify(old)),{key,old})
    let release!:()=>void
    const pending=new Promise<void>(resolve=>{release=resolve})
    await p.route('**/api/'+(delayed==='status'?'status':'artifacts'),async route=>{
      if(delayed==='failed catalog')return route.abort()
      await pending
      await route.continue()
    },{times:1})
    await p.goto('/')
    const refreshed=p.waitForResponse(r=>r.url().endsWith('/api/status'))
    await button(p,'识图导览').click()
    await refreshed
    await expect(p.locator('.examples')).toBeVisible()
    const recognized=delayed==='artifacts after recognition'
    if(recognized){
      await p.getByLabel('选择图录样例 1').click()
      await button(p,'开始识别').click()
      await expect(p.locator('.facts h2')).toContainText('后母戊')
      await button(p,'加入对比').click()
    }
    await button(p,'关闭').click()
    try{
      expect(await p.evaluate(k=>JSON.parse(sessionStorage.getItem(k)!),key)).toEqual(old)
    }finally{release()}
    if(delayed==='failed catalog')await button(p,'重新加载').click()
    await expect(p.locator('article')).toHaveCount(count)
    await visit(p)
    await expect(p.locator('.footprints button')).toHaveText(recognized?['四羊方尊','后母戊鼎']:['四羊方尊'])
    await expect(p.locator('.stop-title .muted')).toHaveText(['3 分钟','4 分钟','4 分钟','4 分钟'])
    await expect(p.locator('.itinerary-heading')).toContainText('新石器时代、陶器')
    await button(p,'关闭').click()
    await expect(p.locator('.tray')).toContainText('鹰形陶鼎')
    const saved=await p.evaluate(k=>JSON.parse(sessionStorage.getItem(k)!),key)
    expect(saved.seen).toEqual(recognized?[ids.siyang,ids.houmuwu]:[ids.siyang])
    if(recognized)expect(saved).toMatchObject({current:ids.houmuwu,recent:[ids.siyang,ids.houmuwu],compare:[ids.eagle,ids.houmuwu]})
  })
}

test('reset stays disabled until the previous visit can be loaded and cleared',async({page:p,request})=>{
  const {version,mode}=await (await request.get('/api/status')).json()
  const key='tour-'+version+'-'+mode
  const old={seen:[ids.siyang],current:ids.siyang,questions:3,compare:[ids.eagle],
    plan:{theme:[],budget:5,stops:[{id:ids.houmuwu,minutes:5}]}}
  await p.addInitScript(({key,old})=>{
    if(!sessionStorage.getItem(key))sessionStorage.setItem(key,JSON.stringify(old))
  },{key,old})
  let release!:()=>void
  const pending=new Promise<void>(resolve=>{release=resolve})
  await p.route('**/api/artifacts',async r=>{await pending;await r.continue()},{times:1})
  await p.goto('/')
  await visit(p)
  const reset=button(p,'开始新参观')
  try{
    await expect(reset).toBeVisible()
    expect(await reset.isDisabled()).toBe(true)
    await expect(p.locator('.trip [role="status"]')).toContainText('恢复参观记录')
  }finally{release()}
  await expect(reset).toBeEnabled()
  await expect(p.locator('.ledger')).toContainText('已提问 3 次')
  await reset.click()
  await button(p,'确认开始新参观').click()
  await expect(p.locator('.work-dialog')).not.toBeVisible()
  await p.reload()
  await expect(p.locator('article')).toHaveCount(count)
  await visit(p)
  await expect(p.locator('.ledger')).toContainText('已提问 0 次')
  await expect(p.locator('.footprints button,.stop')).toHaveCount(0)
  expect(await p.evaluate(k=>JSON.parse(sessionStorage.getItem(k)!).compare,key)).toEqual([])
})

test('a capability refresh cannot switch visits to another catalog',async({page:p,request})=>{
  const status=await (await request.get('/api/status')).json()
  await p.goto('/')
  await open(p,ids.siyang)
  await closeArchive(p)
  const mode=status.mode==='full'?'demo':'full'
  await p.route('**/api/status',route=>route.fulfill({json:{...status,mode}}))
  await button(p,'识图导览').click()
  await expect(p.locator('.examples')).toBeVisible()
  await button(p,'关闭').click()
  await visit(p)
  await expect(p.locator('.footprints button')).toHaveText(['四羊方尊'])
  await p.reload()
  await expect(p.locator('article')).toHaveCount(count)
  await visit(p)
  await expect(p.locator('.footprints button')).toHaveCount(0)
  await p.unroute('**/api/status')
  await p.reload()
  await expect(p.locator('article')).toHaveCount(count)
  await visit(p)
  await expect(p.locator('.footprints button')).toHaveText(['四羊方尊'])
})
