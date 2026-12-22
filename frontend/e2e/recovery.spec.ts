import {test,expect,type Page} from '@playwright/test'
import {resolve} from 'node:path'
import {count,enableMockChat,ids} from './catalog'

const button=(p:Page,name:string)=>p.getByRole('button',{name,exact:true})
const input=(p:Page)=>p.getByLabel('向讲解员提问')
const change=(p:Page)=>p.getByLabel('换个讲法')
const archive=(p:Page)=>p.locator('[data-artifact="'+ids.siyang+'"] .card-link').click()
const hotspot=(p:Page,name:string)=>p.locator('.photo-study .small-btn').filter({hasText:name})
const ledger=(p:Page)=>p.locator('.ledger b').last()
const ready=(p:Page)=>p.locator('.photo-bounds img').evaluate((el:HTMLImageElement)=>el.decode())
async function submit(p:Page,text:string){
  await input(p).fill(text)
  await button(p,'发送').click()
}
type Chat={id:string,question:string,style:string,region?:{image_id:string,x:number},rewrite_of?:string}
async function mockChat(p:Page,results:(number|Promise<number>)[]){
  const bodies:Chat[]=[]
  await p.route('**/api/chat',async route=>{
    bodies.push(route.request().postDataJSON())
    const n=bodies.length,status=await results[n-1]
    if(status!==200)return route.fulfill({status:status??500,json:{detail:'请求失败'}})
    const event={turn_id:bodies[n-1].rewrite_of||'t'+n,passages:[],sources:[]}
    return route.fulfill({contentType:'text/event-stream',body:
      'event: delta\ndata: {"text":"回答'+n+'"}\n\nevent: done\ndata: '+JSON.stringify(event)+'\n\n'})
  })
  return bodies
}
async function openUpload(p:Page,objects:string[]){
  let n=0
  await p.route('**/api/recognitions',async route=>{
    const card=await (await p.request.get('/api/artifacts/'+objects[n++])).json()
    return route.fulfill({json:{status:'matched',id:'photo-'+n,engine:'local',adjudicated:false,notice:null,candidates:[card]}})
  })
  await button(p,'拍照识宝').click()
}
async function upload(p:Page,name='eval/siyang-example'){
  await p.locator('input[type=file]').setInputFiles(resolve('../data/nmc',name+'.jpg'))
  await button(p,'开始识别').click()
  await expect(input(p)).toBeVisible()
  await button(p,'我的照片').click()
  await ready(p)
}
async function draw(p:Page,x:number){
  await button(p,'圈选提问').click()
  const image=p.locator('.photo-bounds img')
  await image.scrollIntoViewIfNeeded()
  const rect=(await image.boundingBox())!
  await p.mouse.move(rect.x+x*rect.width,rect.y+0.3*rect.height)
  await p.mouse.down()
  await p.mouse.move(rect.x+(x+0.2)*rect.width,rect.y+0.6*rect.height)
  await p.mouse.up()
  await expect(p.getByAltText('局部预览')).toBeVisible()
}
test.beforeEach(async({page})=>{
  await enableMockChat(page)
  await page.goto('/')
  await expect(page.locator('article')).toHaveCount(count)
})

test('repeated questions retain the right region, answers and session after expiry',async({page:p})=>{
  const sent=await mockChat(p,[200,200,410,200,200,200])
  await archive(p)
  await ready(p)
  for(const label of ['卷角羊头','肩部盘龙']){
    await hotspot(p,label).click()
    await submit(p,'这里是什么？')
    await expect(change(p).last()).toBeEnabled()
  }
  await expect(change(p)).toHaveCount(2)
  await p.locator('.angles button').nth(1).click()
  await change(p).first().selectOption('儿童')
  await button(p,'新建会话并重试').click()
  await expect(button(p,'儿童')).toBeVisible()
  expect(sent[0].region).not.toEqual(sent[1].region)
  expect(sent[2].rewrite_of).toBe('t1')
  expect(sent[3]).toMatchObject({region:sent[0].region,style:'儿童',question:'这里是什么？'})
  expect(sent[3].id).not.toBe(sent[0].id)
  expect(sent[3].rewrite_of).toBeUndefined()
  await button(p,'原答 · 普通游客').first().click()
  await expect(p.locator('.turn .bubble')).toHaveText(['回答1','回答2'])
  await change(p).first().selectOption('专业')
  await expect(button(p,'专业')).toBeVisible()
  expect(sent[4].rewrite_of).toBe('t4')
  await change(p).last().selectOption('英文')
  await expect(button(p,'英文')).toBeVisible()
  expect(sent[5].rewrite_of).toBeUndefined()
  expect(sent[5].region).toEqual(sent[1].region)
  await button(p,'本次参观').click()
  await expect(ledger(p)).toHaveText('2')
})

test('a fresh photo needs a fresh crop and recovered rewrites retain the original answer',async({page:p})=>{
  const sent=await mockChat(p,[200,410,200,200])
  await openUpload(p,[ids.siyang,ids.siyang])
  await upload(p)
  await draw(p,0.1)
  await submit(p,'圈中有什么？')
  await change(p).selectOption('儿童')
  await button(p,'重新选择照片').click()
  await upload(p,'eval/siyang-2008')
  await expect(input(p)).toHaveValue('圈中有什么？')
  await expect(p.getByAltText('局部预览')).toHaveCount(0)
  await expect(button(p,'发送')).toBeDisabled()
  await draw(p,0.55)
  await button(p,'发送').click()
  await expect(button(p,'儿童')).toBeVisible()
  expect(sent[2]).toMatchObject({id:'photo-2',region:{image_id:'visitor'},style:'儿童'})
  expect(sent[2].region).not.toEqual(sent[0].region)
  expect(sent[2].rewrite_of).toBeUndefined()
  await button(p,'原答 · 普通游客').click()
  await expect(p.locator('.turn .bubble')).toHaveText('回答1')
  await expect(p.locator('.query img')).toHaveCount(0)
  await change(p).selectOption('专业')
  await expect(button(p,'专业')).toBeVisible()
  expect(sent[3].rewrite_of).toBe('t3')
  await button(p,'本次参观').click()
  await expect(ledger(p)).toHaveText('1')
  expect(await p.evaluate(()=>JSON.stringify([localStorage,sessionStorage]))).not.toMatch(/圈中有什么|data:image|回答1/)
})

test('first photo question counts once after recovery, changing objects discards a pending question',async({page:p})=>{
  await mockChat(p,[410,503,200,410])
  await openUpload(p,[ids.siyang,ids.siyang,ids.houmuwu])
  await upload(p)
  await submit(p,'羊角在哪里？')
  await button(p,'重新选择照片').click()
  await upload(p)
  await button(p,'发送').click()
  await expect(button(p,'重试')).toBeVisible()
  await button(p,'本次参观').click()
  await expect(ledger(p)).toHaveText('0')
  await p.keyboard.press('Escape')
  await button(p,'重试').click()
  await expect(p.locator('.turn .bubble')).toHaveText('回答3')
  await submit(p,'这有几只羊？')
  await button(p,'重新选择照片').click()
  await upload(p,ids.houmuwu)
  await expect(input(p)).toHaveValue('')
  await expect(p.locator('.conversation')).not.toContainText('羊')
  await button(p,'本次参观').click()
  await expect(ledger(p)).toHaveText('1')
})

test('a late failure or successful retry never replaces the next draft',async({page:p})=>{
  let fail!:(status:number)=>void
  const sent=await mockChat(p,[new Promise<number>(resolve=>{fail=resolve}),200])
  await archive(p)
  await ready(p)
  await hotspot(p,'卷角羊头').click()
  const started=p.waitForRequest(r=>r.url().endsWith('/api/chat'))
  await submit(p,'问题甲')
  await started
  await input(p).fill('问题乙')
  fail(503)
  await expect(button(p,'重试')).toBeVisible()
  await expect(input(p)).toHaveValue('问题乙')
  await hotspot(p,'肩部盘龙').click()
  await p.getByLabel('讲解风格').selectOption('专业')
  await button(p,'重试').click()
  await expect(change(p)).toBeVisible()
  expect(sent[1]).toEqual(sent[0])
  await expect(input(p)).toHaveValue('问题乙')
  await button(p,'本次参观').click()
  await expect(ledger(p)).toHaveText('1')
})

test('comparison keeps answers and the provider notice readable at 200% text',async({page:p})=>{
  await mockChat(p,[200])
  await p.emulateMedia({reducedMotion:'reduce'})
  await p.setViewportSize({width:390,height:844})
  await p.evaluate(()=>{document.documentElement.style.fontSize='200%'})
  await p.locator('[data-artifact="'+ids.houmuwu+'"] .card-compare').click()
  await p.locator('.tray .small-btn').click()
  await p.getByLabel('添加文物').selectOption(ids.eagle)
  await submit(p,'它们有什么不同？')
  const answer=p.getByText('回答1',{exact:true})
  await expect(answer).toBeVisible()
  await answer.evaluate(el=>el.scrollIntoView({block:'center'}))
  await expect(answer).toBeInViewport({ratio:0.99})
  await p.getByRole('dialog',{name:'参观工具'}).evaluate(el=>{el.scrollTop=el.scrollHeight})
  await expect(p.getByText(/将发往 DeepSeek/)).toBeInViewport({ratio:0.99})
})

test('automatic comparison retries and rewrites stay out of the question total',async({page:p})=>{
  await mockChat(p,[410,200,200,200])
  for(const id of [ids.siyang,ids.houmuwu])await p.locator('[data-artifact="'+id+'"] .card-compare').click()
  await p.locator('.tray .small-btn').click()
  await button(p,'总结异同').click()
  await button(p,'新建会话并重试').click()
  await change(p).selectOption('英文')
  await expect(button(p,'英文')).toBeVisible()
  await submit(p,'哪个更高？')
  await expect(change(p)).toHaveCount(2)
  await p.reload()
  await button(p,'本次参观').click()
  await expect(ledger(p)).toHaveText('1')
  await button(p,'开始新参观').click()
  await button(p,'确认开始新参观').click()
  await button(p,'本次参观').click()
  await expect(ledger(p)).toHaveText('0')
})
