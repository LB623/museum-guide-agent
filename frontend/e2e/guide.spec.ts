import {test, expect, type Page} from '@playwright/test'
import {readFileSync} from 'node:fs'
import {resolve} from 'node:path'

const photo=(name:string)=>resolve('../data/eval',name)

test.beforeEach(async({page})=>{
  await page.goto('/')
  await expect(page.locator('article')).toHaveCount(8)
})

async function openUpload(page:Page){
  await page.getByRole('button',{name:'拍照识宝'}).click()
  await expect(page.getByLabel('选择实拍样例 1')).toBeVisible()
}

test('demo search agrees with the API for full fields and cross-field strings',async({page,request})=>{
  const status=await (await request.get('/api/status')).json()
  expect(status).toMatchObject({mode:'demo',count:8,configured:{chat:false,embedding:false}})
  for(const q of ['青铜器商','商代晚期',' 商 ','鸮','尊商','瓷器','']){
    const list=await (await request.get('/api/artifacts',{params:{q}})).json()
    await page.getByRole('searchbox').fill(q)
    await expect.poll(()=>page.locator('article').evaluateAll(rows=>rows.map(r=>r.dataset.artifact).sort()))
      .toEqual(list.map((r:{id:string})=>r.id).sort())
  }
  await page.locator('[data-artifact="nmc-owl"] .card-link').click()
  await expect(page.getByText('它为什么站得稳？')).toBeVisible()
  await expect(page.getByText('釉面为什么有裂纹？')).toHaveCount(0)
})

test('demo keeps full-only favorites and offers reset only for filtered results',async({page})=>{
  const favorites=page.getByRole('button',{name:'我的收藏'})
  const reset=page.getByRole('button',{name:'清除筛选'})
  await favorites.click()
  await expect(page.getByText(/暂无收藏/)).toBeVisible()

  // Simulate returning from the full catalog with only a full-only ID saved.
  await page.evaluate(()=>localStorage.setItem('nmc-collection',JSON.stringify(['nmc-extra'])))
  await page.reload()
  await favorites.click()
  const unavailable=page.getByText(/收藏记录已保留/)
  await expect(unavailable).toBeVisible()
  await expect(reset).toHaveCount(0)

  await page.getByRole('button',{name:'探索馆藏'}).click()
  await page.getByRole('button',{name:'收藏四羊青铜方尊',exact:true}).click()
  await favorites.click()
  await page.getByRole('searchbox').fill('鸮尊')
  await reset.click()
  await expect(page.locator('article h3')).toHaveText(['四羊青铜方尊'])
  await page.getByRole('button',{name:'取消收藏四羊青铜方尊'}).click()
  await expect(unavailable).toBeVisible()
  expect(await page.evaluate(()=>JSON.parse(localStorage.getItem('nmc-collection')!))).toEqual(['nmc-extra'])
})

test('a similar out-of-gallery object can be rejected without recording a visit', async({page,request})=>{
  const card=await (await request.get('/api/artifacts/nmc-owl')).json()
  let confirm=0
  await page.route('**/api/recognitions/*/confirm',route=>{confirm++;return route.abort()})
  await page.route('**/api/recognitions',route=>route.fulfill({json:{
    status:'confirm',id:'pending',candidates:[{...card,museum:'中国国家博物馆'}]
  }}))
  await openUpload(page)
  await page.locator('input[type=file]').setInputFiles(photo('henan-owl-2021.jpg'))
  await page.getByText('开始识别').click()
  const candidate=page.locator('.candidate')
  await expect(candidate).toContainText('中国国家博物馆')
  await expect(candidate).toContainText('鸮尊')
  await expect(candidate).toContainText('45.9')
  const removed=page.waitForRequest(req=>req.method()==='DELETE'&&req.url().endsWith('/api/visits/pending'))
  await page.getByText('都不是 / 无法判断').click()
  await removed
  await expect(page.locator('.drop')).toBeVisible()
  await expect(page.locator('.conversation')).toHaveCount(0)
  expect(confirm).toBe(0)
  await page.getByRole('button',{name:'关闭',exact:true}).click()
  await page.getByRole('button',{name:'本次参观'}).click()
  await expect(page.locator('.ledger b').first()).toHaveText('0')
})

test('410 in an archive restarts on request and resends only the last question',async({page,request})=>{
  const bodies:{id:string,question:string}[]=[]
  await page.route('**/api/chat',async route=>{
    const body=route.request().postDataJSON()
    bodies.push(body)
    if(bodies.length===1){
      await request.delete('/api/visits/'+body.id)
      return route.continue()
    }
    return route.fulfill({contentType:'text/event-stream',body:
      'event: delta\ndata: {"text":"第二次请求已完成"}\n\nevent: done\ndata: {"sources":[],"passages":[]}\n\n'})
  })
  await page.getByRole('button',{name:'查看档案',exact:true}).click()
  await page.getByText('为什么叫四羊方尊？').click()
  const restart=page.getByText('新建会话并重试')
  await expect(restart).toBeVisible()
  expect(bodies).toHaveLength(1)
  await restart.click()
  await expect(page.getByText('第二次请求已完成')).toBeVisible()
  expect(bodies).toHaveLength(2)
  expect(bodies[0].id).not.toBe(bodies[1].id)
  expect(bodies[0].question).toBe(bodies[1].question)
})

test('410 with a photo requests a new photo instead of creating a text-only visit',async({page,request})=>{
  const card=await (await request.get('/api/artifacts/nmc-siyang')).json()
  let visits=0
  page.on('request',req=>{if(req.url().endsWith('/api/visits'))visits++})
  await page.route('**/api/recognitions',route=>route.fulfill({json:{
    status:'matched',id:'expired-image',candidates:[card]
  }}))
  await openUpload(page)
  await page.locator('input[type=file]').setInputFiles(photo('pot-01.jpg'))
  await page.getByText('开始识别').click()
  await page.getByText('为什么叫四羊方尊？').click()
  await expect(page.getByText('重新选择照片',{exact:true})).toBeVisible()
  await expect(page.locator('.photo-context,.composer')).toHaveCount(0)
  await page.getByText('重新选择照片',{exact:true}).click()
  await expect(page.locator('.drop')).toBeVisible()
  expect(visits).toBe(0)
})

test('late sample cannot replace preview or submitted local file',async({page})=>{
  const local=photo('henan-owl-2021.jpg')
  let release!:()=>void
  const delay=new Promise<void>(r=>{release=r})
  await page.route('**/api/examples/siyang-example.jpg',async route=>{
    if(route.request().resourceType()!=='fetch')return route.continue()
    await delay
    await route.fulfill({path:photo('pot-01.jpg')})
  })
  await openUpload(page)
  const started=page.waitForRequest(r=>r.url().endsWith('/siyang-example.jpg')&&r.resourceType()==='fetch')
  await page.getByLabel('选择实拍样例 1').click()
  await started
  await page.locator('input[type=file]').setInputFiles(local)
  release()
  const preview=page.getByAltText('待识别照片')
  await expect(preview).toBeVisible()
  const size=await preview.evaluate(async node=>(await (await fetch((node as HTMLImageElement).src)).blob()).size)
  expect(size).toBe(readFileSync(local).length)
  const uploaded=page.waitForResponse(r=>r.url().endsWith('/api/recognitions'))
  await page.getByText('开始识别').click()
  expect((await uploaded).status()).toBe(200)
  await expect(page.getByText('未找到匹配的馆藏')).toBeVisible()
})
