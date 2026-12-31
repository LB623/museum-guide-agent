import {test, expect, type APIRequestContext, type Page} from '@playwright/test'
import {copyFileSync,readFileSync,renameSync} from 'node:fs'
import {resolve} from 'node:path'
import type {Card,Detail} from '../src/store'
import {count,full,ids} from './catalog'

const photo=(url:string)=>resolve('../data',url.slice(1))
const recognize=(page:Page)=>page.getByRole('button',{name:'开始识别',exact:true}).click()

test.beforeEach(async({page})=>{
  await page.goto('/')
  await expect(page.locator('article')).toHaveCount(count)
})

async function detail(request:APIRequestContext,n=0):Promise<Detail>{
  const cards:Card[]=await (await request.get('/api/artifacts')).json()
  return (await request.get('/api/artifacts/'+cards[n].id)).json()
}

async function openUpload(page:Page){
  await page.getByRole('button',{name:'拍照识宝'}).click()
  await expect(page.getByLabel('选择图录样例 1')).toBeVisible()
}

async function ask(page:Page,question:string){
  const sent=page.waitForRequest(req=>req.url().endsWith('/api/chat'))
  await page.getByLabel('向讲解员提问').fill(question)
  await page.getByRole('button',{name:'发送'}).click()
  await expect(page.locator('.turn').last().locator('.references')).toBeVisible()
  return (await sent).postDataJSON()
}

test('combined search agrees with API and reset clears every field',async({page,request})=>{
  const status=await (await request.get('/api/status')).json()
  expect(status).toMatchObject({museum:'中国国家博物馆',mode:full?'full':'demo',count,local:true,configured:{chat:false,embedding:false}})
  const {name,dynasty,material,category,parts,aliases}=await detail(request)
  for(const q of [name,parts[0].name,aliases[0]||name,'青铜器商',' 商 ','尊商','瓷器','不存在的名称','']){
    const list=await (await request.get('/api/artifacts',{params:{q}})).json()
    await page.getByRole('searchbox').fill(q)
    await expect.poll(()=>page.locator('article').evaluateAll(rows=>rows.map(r=>r.dataset.artifact).sort()))
      .toEqual(list.map((r:{id:string})=>r.id).sort())
  }
  await page.getByLabel('按朝代筛选').selectOption(dynasty)
  await page.getByLabel('按材质筛选').selectOption(material)
  await page.getByRole('button',{name:category,exact:true}).click()
  const combined=page.waitForResponse(res=>{
    const params=new URL(res.url()).searchParams
    return params.get('q')===name&&params.get('dynasty')===dynasty&&params.get('category')===category&&params.get('material')===material
  })
  await page.getByRole('searchbox').fill(name)
  expect((await combined).ok()).toBe(true)
  await expect(page.locator('article')).toHaveCount(1)
  await page.getByRole('button',{name:'重置'}).click()
  await expect(page.locator('article')).toHaveCount(count)
  const crown=await detail(request,5)
  await page.getByLabel('按材质筛选').selectOption('金')
  await expect(page.locator('[data-artifact="'+crown.id+'"]')).toHaveCount(1)
  await expect(page.locator('article')).toHaveCount((await (await request.get('/api/artifacts',{params:{material:'金'}})).json()).length)
})

test('favorites keep unavailable records and offer reset only for filtered results',async({page})=>{
  const favorites=page.getByRole('button',{name:'我的收藏'})
  const reset=page.getByRole('button',{name:'清除筛选'})
  await favorites.click()
  await expect(page.getByText(/暂无收藏/)).toBeVisible()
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

test('suggested questions follow the selected artifact',async({page})=>{
  await page.locator('[data-artifact="'+ids.siyang+'"] .card-link').click()
  await expect(page.locator('.prompts')).toContainText('为什么叫四羊方尊？')
  await expect(page.locator('.prompts')).not.toContainText('它有几根柱足？')
})

test('offline whole photo recognition and subsequent part-specific chat',async({page,request})=>{
  const item=await detail(request)
  await openUpload(page)
  await page.getByLabel('选择图录样例 1').click()
  await expect(page.locator('#photo-use')).toContainText('照片在本机识别')
  // Chrome exposes multipart bytes on an intercepted request. Pass the
  // original request through to the real local recognizer unchanged.
  let submitted=''
  await page.route('**/api/recognitions',route=>{
    submitted=route.request().postDataBuffer()?.toString('latin1')||''
    return route.continue()
  })
  await recognize(page)
  await expect(page.locator('.facts h2')).toHaveText(item.name)
  expect(submitted).toContain('name="allow_cloud"\r\n\r\nfalse')
  await expect(page.locator('.facts .engine')).toContainText('本机识图')
  await expect(page.locator('.facts dl')).toContainText(item.museum)
  await expect(page.locator('.angles [aria-pressed=true]')).toHaveText('整体')
  const whole=await ask(page,'它的材质是什么？')
  expect(whole).toMatchObject({artifact_id:item.id,part_id:null,chat_mode:'local'})
  await expect(page.locator('.turn .bubble')).toContainText(item.material)
  const part=item.parts[0]
  await page.locator('[data-part]').first().click()
  await expect(page.locator('.part-detail')).toContainText(part.text)
  const closeup=await ask(page,'请讲讲这处细节')
  expect(closeup).toMatchObject({id:whole.id,artifact_id:item.id,part_id:part.id,chat_mode:'local'})
  await expect(page.locator('.turn .bubble').last()).toContainText(part.text)
})

test('offline detail requires a choice before opening, can be rejected or viewed as a whole',async({page,request})=>{
  await page.setViewportSize({width:390,height:844})
  const basin:Detail=await (await request.get('/api/artifacts/'+ids.basin)).json()
  const focus=basin.parts.find(p=>p.name==='人面与头饰')!
  async function submit(){
    await page.locator('input[type=file]').setInputFiles(photo(focus.image.url))
    const ready=page.waitForResponse(r=>r.url().endsWith('/api/recognitions'))
    await recognize(page)
    const result=await (await ready).json()
    expect(result.status).toBe('confirm')
    await expect(page.locator('.candidate')).toContainText(basin.name)
    await expect(page.locator('.candidate')).toContainText(focus.name)
    await expect(page.getByLabel('向讲解员提问')).toHaveCount(0)
    expect(await page.getByRole('dialog',{name:'智能导览'}).evaluate(d=>d.scrollWidth<=d.clientWidth+1)).toBe(true)
    return result.id
  }
  await openUpload(page)
  const denied=await submit()
  const forgotten=page.waitForResponse(r=>r.url().endsWith('/api/visits/'+denied)&&r.request().method()==='DELETE')
  await page.getByRole('button',{name:/都不是/}).click()
  await forgotten
  await page.getByRole('button',{name:'关闭',exact:true}).click()
  await page.locator('nav button').filter({hasText:'本次参观'}).click()
  await expect(page.locator('.ledger b').first()).toHaveText('0')
  await page.reload()
  await openUpload(page)
  const expired=await submit()
  await request.delete('/api/visits/'+expired)
  await page.getByRole('button',{name:'确认部位'}).click()
  await expect(page.getByRole('alert')).toContainText('重新识别')
  await expect(page.getByAltText('待识别照片')).toHaveCount(0)
  await expect(page.getByRole('button',{name:'开始识别'})).toHaveCount(0)
  await submit()
  await page.getByRole('button',{name:'只看整件'}).click()
  await expect(page.locator('.facts > h2')).toHaveText(basin.name)
  await expect(page.locator('.part-detail')).toHaveCount(0)
  expect((await ask(page,'请介绍整件文物')).part_id).toBeNull()
  await page.getByRole('button',{name:'换图',exact:true}).click()
  await submit()
  await page.getByRole('button',{name:'确认部位'}).click()
  await expect(page.locator('.part-detail h2')).toHaveText(focus.name)
  expect((await ask(page,'这处细节有什么特点？')).part_id).toBe(focus.id)
})

test('changing a choice after a lost confirmation releases the old session and keeps the photo',async({page,request})=>{
  await openUpload(page)
  const basin:Detail=await (await request.get('/api/artifacts/'+ids.basin)).json()
  await page.locator('input[type=file]').setInputFiles(photo(basin.parts[0].image.url))
  const ready=page.waitForResponse(r=>r.url().endsWith('/api/recognitions'))
  await recognize(page)
  const {id}=await (await ready).json()
  await page.route('**/api/recognitions/'+id+'/confirm',async route=>{
    expect((await route.fetch()).ok()).toBe(true)
    await route.abort('failed')
  },{times:1})
  await page.getByRole('button',{name:'确认部位'}).click()
  await expect(page.getByRole('alert')).toBeVisible()
  const released=page.waitForResponse(r=>r.url().endsWith('/api/visits/'+id)&&r.request().method()==='DELETE',{timeout:4000})
  await page.getByRole('button',{name:'只看整件'}).click()
  expect((await released).ok()).toBe(true)
  await expect(page.getByRole('alert')).toContainText('重新识别')
  await expect(page.getByAltText('待识别照片')).toBeVisible()
  await recognize(page)
  await page.getByRole('button',{name:'只看整件'}).click()
  await expect(page.locator('.facts > h2')).toHaveText(basin.name)
  await expect(page.locator('.part-detail')).toHaveCount(0)
})

test('settings builds only Qwen image vectors, resumes after failure and identifies the result engine',async({page,request})=>{
  // All cloud operations and key writes are simulated, including status changes.
  const card=await detail(request)
  const service=await (await request.get('/api/status')).json()
  const total=service.photo_count
  let saved=false,ready=false,starts=0
  await page.route('**/api/status',route=>route.fulfill({json:{
    ...service,images:ready,configured:{chat:false,embedding:saved}
  }}))
  await page.route(/\/api\/settings(?:\/embedding)?$/,route=>{
    if(route.request().method()==='PUT')saved=true
    return route.fulfill({json:{
      chat:{source:'none',model:'deepseek-flash',has_environment:false},
      embedding:{source:saved?'local':'none',model:'qwen3-vl-embedding',has_environment:false}
    }})
  })
  await page.route('**/api/index/images',route=>{
    const start=route.request().method()==='POST'
    if(start){
      expect(route.request().headers()['x-requested-with']).toBe('guide')
      starts++
    }
    ready=!start&&starts===2
    const completed=ready?total:starts?1:0
    return route.fulfill({json:{
      status:start?'running':ready?'completed':starts?'failed':'idle',
      total,completed,pending:total-completed,ready,message:starts===1?'百炼连接中断。':''
    }})
  })
  await page.getByRole('link',{name:'模型设置'}).click()
  const build=page.getByRole('button',{name:'计算图像向量',exact:true})
  await expect(build).toBeDisabled()
  await expect(page.locator('.image-index')).toContainText('请先保存 Qwen 密钥')
  await expect(page.locator('#index-use')).toContainText('按调用量计费')
  await page.getByLabel('Qwen API Key').fill('mock-key-only')
  await page.getByRole('form',{name:'Qwen 设置'}).getByText('保存密钥').click()
  await build.click()
  await expect(page.getByRole('button',{name:'正在计算…'})).toBeDisabled()
  await expect(page.locator('.image-index')).toContainText('百炼连接中断')
  await expect(page.locator('progress')).toHaveAttribute('value','1')
  await page.getByText('继续计算图像向量').click()
  await expect(page.locator('.image-index')).toContainText('已就绪')
  await expect(page.locator('progress')).toHaveAttribute('value',String(total))
  expect(starts).toBe(2)
  await page.getByRole('button',{name:'返回馆藏'}).click()
  await openUpload(page)
  await expect(page.locator('#photo-use')).toContainText('发送至百炼 Qwen')
  await expect(page.locator('#photo-use')).toContainText('Qwen3-VL-Plus')
  await page.getByLabel('选择图录样例 1').click()
  await expect(page.locator('#photo-use')).toContainText('可能产生费用')
  await page.route('**/api/recognitions',route=>{
    expect(route.request().postDataBuffer()?.toString('latin1')).toContain('name="allow_cloud"\r\n\r\ntrue')
    return route.fulfill({json:{
      status:'matched',id:'qwen-visit',engine:'qwen',adjudicated:false,notice:null,candidates:[card]
    }})
  })
  await recognize(page)
  await expect(page.locator('.facts .engine')).toHaveText('百炼 Qwen 识图')
})

test('mobile: real part upload, provenance, local follow-up and returning to whole view',async({page,request})=>{
  await page.setViewportSize({width:375,height:812})
  const item=await detail(request)
  const part=item.parts[0]
  await openUpload(page)
  await page.locator('input[type=file]').setInputFiles(photo(part.image.url))
  await recognize(page)
  await expect(page.locator('.part-detail h2')).toHaveText(part.name)
  await expect(page.locator('.viewer img')).toHaveAttribute('src',part.image.url)
  await expect(page.locator('.part-detail .external')).toHaveAttribute('href',part.url)
  await expect(page.locator('.caption')).toHaveAttribute('href',part.image.source)
  if(part.image.crop){
    await page.getByText('在原图中定位').click()
    const frame=page.locator('.locator rect')
    await expect(frame).toHaveAttribute('width',String(part.image.crop[2]-part.image.crop[0]))
    await page.getByLabel('放大文物图片').click()
    await expect(page.locator('.lightbox .locator')).toBeVisible()
    await page.keyboard.press('Escape')
    await expect(page.locator('.lightbox')).toHaveCount(0)
    await page.getByText('返回局部').click()
  }
  await page.getByText('追问这处细节').click()
  const body=await ask(page,'这处细节有什么特点？')
  expect(body).toMatchObject({artifact_id:item.id,part_id:part.id})
  await expect(page.locator('.turn .bubble')).toContainText(part.text)
  await page.getByText('返回档案').click()
  await page.getByRole('button',{name:'整体',exact:true}).click()
  await expect(page.locator('.viewer img')).toHaveAttribute('src',item.cover)
  await expect(page.locator('.part-detail')).toHaveCount(0)
  expect(await page.locator('.reading').evaluate(r=>r.scrollWidth-r.clientWidth)).toBe(0)
})

for(const matched of [true,false]){
  test(matched?'Qwen resolves a local match directly to the right detail without a vector index':
    'an inconclusive Qwen decision requests another photo without recording a visit',async({page,request})=>{
    const card=await detail(request,6),part=card.parts[0]
    const state=await (await request.get('/api/status')).json()
    await page.route('**/api/status',route=>route.fulfill({json:{
      ...state,images:false,configured:{embedding:true,chat:false}
    }}))
    let confirm=0
    await page.route('**/api/recognitions/*/confirm',route=>{confirm++;return route.abort()})
    const notice=matched?'已核对图录中的部位。':'照片中的细节不足，请补拍相邻纹饰。'
    await page.route('**/api/recognitions',route=>{
      expect(route.request().postDataBuffer()?.toString('latin1')).toContain('name="allow_cloud"\r\n\r\ntrue')
      return route.fulfill({json:{
        status:matched?'matched':'unmatched',id:matched?'auto-detail':null,
        engine:'local',adjudicated:true,notice,candidates:matched?[{...card,part}]:[]
      }})
    })
    await openUpload(page)
    await expect(page.locator('#photo-use')).toContainText('先在本机检索')
    await expect(page.locator('#photo-use')).toContainText('Qwen3-VL-Plus')
    await expect(page.locator('#photo-use')).toContainText('可能产生费用')
    await page.locator('input[type=file]').setInputFiles(photo(part.image.url))
    await recognize(page)
    await expect(page.locator('.engine')).toContainText('已尝试 Qwen3-VL-Plus 比对')
    await expect(page.getByText(notice,{exact:true})).toBeVisible()
    await expect(page.locator('.candidate,.confirm-head,.reject')).toHaveCount(0)
    await expect(page.getByRole('button',{name:/确认文物|都不是|无法判断/})).toHaveCount(0)
    if(matched){
      await expect(page.locator('.part-detail h2')).toHaveText(part.name)
      await expect(page.locator('.viewer img')).toHaveAttribute('src',part.image.url)
      await expect(page.locator('.facts > h2')).toHaveText(card.name)
      await expect(page.locator('.facts dl')).toContainText(card.museum)
      await expect(page.locator('.facts dl')).toContainText(card.dimensions)
      await expect(page.getByLabel('向讲解员提问')).toBeVisible()
    }else{
      await expect(page.locator('.no-match')).toContainText('请补拍')
      await expect(page.getByText('换张照片')).toBeVisible()
      await expect(page.locator('.conversation,.reader')).toHaveCount(0)
    }
    expect(confirm).toBe(0)
    await page.getByRole('button',{name:'关闭',exact:true}).click()
    await page.locator('nav button').filter({hasText:'本次参观'}).click()
    await expect(page.locator('.ledger b').first()).toHaveText(matched?'1':'0')
  })
}

test('a newly configured cloud model cannot receive a photo before its disclosure appears',async({page,request})=>{
  let enabled=false,uploads=0
  const state=await (await request.get('/api/status')).json()
  await page.route('**/api/status',route=>route.fulfill({json:{
    ...state,images:false,configured:{embedding:enabled,chat:false}
  }}))
  await page.route('**/api/recognitions',route=>{
    uploads++
    return route.fulfill({json:{
      status:'unmatched',id:null,engine:'local',adjudicated:false,notice:'百炼暂时不可用。',candidates:[]
    }})
  })
  const refreshed=page.waitForResponse(r=>r.url().endsWith('/api/status'))
  await openUpload(page)
  await refreshed
  await page.locator('input[type=file]').setInputFiles(photo((await detail(request)).cover))
  await expect(page.locator('#photo-use')).toContainText('照片在本机识别')
  enabled=true
  await recognize(page)
  await expect(page.getByRole('alert')).toContainText('照片尚未发送')
  await expect(page.locator('#photo-use')).toContainText('Qwen3-VL-Plus')
  expect(uploads).toBe(0)
  await recognize(page)
  await expect(page.getByText('百炼暂时不可用。',{exact:true})).toBeVisible()
  expect(uploads).toBe(1)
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
  await page.locator('.prompts button').first().click()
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
  const card=await detail(request)
  let visits=0
  page.on('request',req=>{if(req.url().endsWith('/api/visits'))visits++})
  await page.route('**/api/recognitions',route=>route.fulfill({json:{
    status:'matched',id:'expired-image',engine:'local',adjudicated:false,notice:null,candidates:[card]
  }}))
  await openUpload(page)
  await page.locator('input[type=file]').setInputFiles(photo(card.cover))
  await recognize(page)
  await page.locator('.prompts button').first().click()
  await expect(page.getByText('重新选择照片',{exact:true})).toBeVisible()
  await expect(page.locator('.photo-context,.composer')).toHaveCount(0)
  await page.getByText('重新选择照片',{exact:true}).click()
  await expect(page.locator('.drop')).toBeVisible()
  expect(visits).toBe(0)
})

test('a dropped file that disappears is reported locally and a valid preview survives source removal',async({page,request},info)=>{
  const card=await detail(request)
  await openUpload(page)
  let uploads=0
  page.on('request',req=>{if(req.url().endsWith('/api/recognitions'))uploads++})
  // Use disk-backed files as in Finder/Explorer, not in-memory Playwright buffers.
  async function drag(name:string){
    const path=info.outputPath(name+'.jpg')
    copyFileSync(photo(card.cover),path)
    const source=await page.evaluateHandle(()=>{
      const input=document.createElement('input')
      input.type='file'
      document.body.append(input)
      return input
    })
    await source.setInputFiles(path)
    const dataTransfer=await source.evaluateHandle(input=>{
      const data=new DataTransfer()
      data.items.add(input.files![0])
      input.remove()
      return data
    })
    return {drop:()=>page.locator('.drop').dispatchEvent('drop',{dataTransfer}),
            move:()=>renameSync(path,path+'.moved')}
  }
  const missing=await drag('missing')
  missing.move()
  await missing.drop()
  await expect(page.getByRole('alert')).toContainText('保存到本机')
  await expect(page.getByAltText('待识别照片')).toHaveCount(0)
  await expect(page.getByRole('button',{name:'选择照片',exact:true})).toBeVisible()
  expect(uploads).toBe(0)

  const valid=await drag('valid')
  await valid.drop()
  await page.getByAltText('待识别照片').evaluate((image:HTMLImageElement)=>image.decode())
  valid.move()
  await recognize(page)
  await expect(page.locator('.facts h2')).toHaveText(card.name)
  expect(uploads).toBe(1)
})

test('late sample cannot replace preview or submitted local file',async({page,request})=>{
  const card=await detail(request,1)
  const local=photo(card.cover)
  const example=(await (await request.get('/api/examples')).json())[4]
  let release!:()=>void
  const delay=new Promise<void>(r=>{release=r})
  await page.route('**'+example.path,async route=>{
    if(route.request().resourceType()!=='fetch')return route.continue()
    await delay
    await route.continue()
  })
  await openUpload(page)
  const started=page.waitForRequest(r=>r.url().endsWith(example.path)&&r.resourceType()==='fetch')
  await page.getByLabel('选择实拍样例 1').click()
  await started
  await page.locator('input[type=file]').setInputFiles(local)
  release()
  const preview=page.getByAltText('待识别照片')
  await expect(preview).toBeVisible()
  const size=await preview.evaluate(async node=>(await (await fetch((node as HTMLImageElement).src)).blob()).size)
  expect(size).toBe(readFileSync(local).length)
  const uploaded=page.waitForResponse(r=>r.url().endsWith('/api/recognitions'))
  await recognize(page)
  expect((await uploaded).status()).toBe(200)
  await expect(page.locator('.facts h2')).toHaveText(card.name)
})

test('low information input gives retake guidance',async({page})=>{
  await openUpload(page)
  const image=await page.evaluate(()=>{
    const canvas=document.createElement('canvas')
    canvas.width=canvas.height=512
    canvas.getContext('2d')!.fillRect(0,0,512,512)
    return canvas.toDataURL('image/png').split(',')[1]
  })
  await page.locator('input[type=file]').setInputFiles({name:'blank.png',mimeType:'image/png',buffer:Buffer.from(image,'base64')})
  await recognize(page)
  await expect(page.locator('.no-match')).toContainText('请补拍')
  await expect(page.getByText('换张照片')).toBeVisible()
  await expect(page.locator('.conversation')).toHaveCount(0)
})

test('an independent macro opens its own photo and source without a crop overlay',async({page,request})=>{
  await page.setViewportSize({width:1440,height:960})
  const item=await detail(request,5)
  const part=item.parts.find(p=>!p.image.crop)!
  expect(part).toBeDefined()
  await openUpload(page)
  await page.locator('input[type=file]').setInputFiles(photo(part.image.url))
  await recognize(page)
  await expect(page.locator('.part-detail h2')).toHaveText(part.name)
  await expect(page.locator('.part-detail .summary')).toHaveText(part.text)
  await expect(page.locator('.viewer img')).toHaveAttribute('src',part.image.url)
  await expect(page.locator('.caption')).toContainText('独立实物特写')
  await expect(page.locator('.caption')).toHaveAttribute('href',part.image.source)
  await expect(page.locator('.part-detail .external')).toHaveAttribute('href',part.url)
  await expect(page.getByText('在原图中定位')).toHaveCount(0)
  await ask(page,'这处细节有什么特点？')
  await ask(page,'这件文物用了什么工艺？')
  if(process.env.GUIDE_SCREENSHOTS){
    await page.mouse.move(5,5)
    await page.screenshot({path:'../.qa/ui-macro.jpg',quality:96,animations:'disabled'})
  }
})

test('responsive catalogue and archive keep every action within the viewport',async({page})=>{
  for(const width of [1440,960,720,375,320]){
    await page.setViewportSize({width,height:width===1440?1090:860})
    await expect(page.locator('.hero')).toBeVisible()
    expect(await page.evaluate(()=>document.documentElement.scrollWidth-innerWidth)).toBeLessThanOrEqual(0)
    if(process.env.GUIDE_SCREENSHOTS){
      await page.locator('article .picture img').first().evaluate(img=>(img as HTMLImageElement).decode())
      await page.locator('article .picture img').nth(3).evaluate(img=>(img as HTMLImageElement).decode())
      await page.screenshot({path:'../.qa/ui-'+width+'.jpg',quality:96,animations:'disabled'})
    }
    await page.getByRole('button',{name:'查看档案',exact:true}).click()
    await page.locator('.angles [data-part]').first().click()
    await expect(page.locator('.viewer img')).toBeVisible()
    await expect(page.locator('.part-detail h2')).toBeVisible()
    for(const panel of ['.reading','.reader .dialog-title','.conversation']){
      expect(await page.locator(panel).evaluate(r=>r.scrollWidth-r.clientWidth)).toBe(0)
    }
    if(process.env.GUIDE_SCREENSHOTS)await page.screenshot({path:'../.qa/ui-detail-'+width+'.jpg',animations:'disabled'})
    await page.getByRole('button',{name:'关闭',exact:true}).click()
  }
})

test('every archive and detail displays its own locally decoded photo, source and text',async({page,request})=>{
  test.setTimeout(180000)
  const cards:Card[]=await (await request.get('/api/artifacts')).json()
  const viewer=page.locator('.viewer img')
  for(const card of cards){
    const item:Detail=await (await request.get('/api/artifacts/'+card.id)).json()
    await page.locator('[data-artifact="'+item.id+'"] .card-link').click()
    await expect(viewer).toHaveAttribute('src',item.cover)
    await viewer.evaluate(img=>(img as HTMLImageElement).decode())
    await expect(page.locator('.angles [data-part]')).toHaveCount(item.part_count)
    for(const p of item.parts){
      await page.locator('[data-part="'+p.id+'"]').click()
      await expect(viewer).toHaveAttribute('src',p.image.url)
      await viewer.evaluate(img=>(img as HTMLImageElement).decode())
      await expect(page.locator('.part-detail h2')).toHaveText(p.name)
      await expect(page.locator('.part-detail .summary')).toHaveText(p.text)
      await expect(page.locator('.caption')).toHaveAttribute('href',p.image.source)
      await expect(page.locator('.part-detail .external')).toHaveAttribute('href',p.url)
    }
    await page.getByRole('button',{name:'关闭',exact:true}).click()
  }
})

test('samples use previews until selected, then upload only the original bytes',async({page,request})=>{
  const rows=await (await request.get('/api/examples')).json()
  const paths:string[]=[]
  page.on('request',r=>{if(r.url().includes('/api/examples/'))paths.push(new URL(r.url()).pathname)})
  await openUpload(page)
  await page.locator('.examples img').evaluateAll(images=>Promise.all(images.map(i=>(i as HTMLImageElement).decode())))
  expect(paths).toEqual([])
  await page.getByLabel('选择图录样例 1').click()
  await expect(page.getByAltText('待识别照片')).toBeVisible()
  expect(paths).toEqual([rows[0].path])
  const expected=await (await request.get(rows[0].path)).body()
  let original=false
  await page.route('**/api/recognitions',route=>{
    original=route.request().postDataBuffer()!.includes(expected)
    return route.continue()
  })
  await recognize(page)
  await expect(page.locator('.facts h2')).toBeVisible()
  expect(original).toBe(true)
})

test('offline focus and comparison use the archive without unsupported chat',async({page})=>{
  let calls=0
  page.on('request',r=>{if(r.url().endsWith('/api/chat'))calls++})
  await page.locator('[data-artifact="'+ids.siyang+'"] .card-link').click()
  await expect(page.getByRole('button',{name:'圈选提问'})).toHaveCount(0)
  await page.getByRole('button',{name:'外张方口',exact:true}).click()
  await page.getByText('在原图中定位').click()
  await expect(page.locator('.locator')).toBeVisible()
  await page.keyboard.press('Escape')
  for(const id of [ids.siyang,ids.houmuwu])await page.locator('[data-artifact="'+id+'"] .card-compare').click()
  await page.locator('.tray .small-btn').click()
  await expect(page.getByRole('row',{name:/规格/})).toBeVisible()
  await expect(page.getByText('总结异同',{exact:true})).toHaveCount(0)
  expect(calls).toBe(0)
})

test('per-photo local choice prevents both matching and followup cloud use',async({page,request})=>{
  const state=await (await request.get('/api/status')).json()
  await page.route('**/api/status',route=>route.fulfill({json:{...state,images:true,configured:{embedding:true,chat:true}}}))
  await openUpload(page)
  await page.locator('input[type=file]').setInputFiles(photo((await detail(request)).cover))
  await expect(page.getByLabel('本次仅本机')).toBeVisible()
  await page.getByLabel('本次仅本机').check()
  const sent=page.waitForRequest(r=>r.url().endsWith('/api/recognitions'))
  await recognize(page)
  expect((await sent).postDataBuffer()?.toString('latin1')).toContain('name="allow_cloud"\r\n\r\nfalse')
  expect(await ask(page,'年代？')).toMatchObject({chat_mode:'local',use_photo:false})
})

test('curated question buttons answer from real records with sources',async({page})=>{
  const checks=[
    ['250991',/四只羊.*一角/],['247255',/四根粗足/],['247218',/鱼头与嘴/],
    ['250793',/留有缺口的环/],['247253',/扁鼓/],['247230',/一位舞者.*四位乐人/],
    ['247375',/册命/],['250872',/三个支点/]
  ] as const
  for(const [id,answer] of checks.slice(0,full?8:6)){
    await page.locator('[data-artifact="nmc-'+id+'"] .card-link').click()
    await page.locator('.prompts button').first().click()
    await expect(page.locator('.bubble')).toContainText(answer)
    await expect(page.locator('.references a.external').first()).toHaveAttribute('href',/^https:\/\/www.chnmuseum.cn\//)
    await page.keyboard.press('Escape')
  }
})

test('an expired confirmation revokes the old photo without waiting for another upload',async({page,request})=>{
  await openUpload(page)
  const basin:Detail=await (await request.get('/api/artifacts/'+ids.basin)).json()
  await page.locator('input[type=file]').setInputFiles(photo(basin.parts[0].image.url))
  const url=await page.getByAltText('待识别照片').evaluate((img:HTMLImageElement)=>img.src)
  await page.route('**/api/recognitions/*/confirm',route=>route.fulfill({status:410,json:{detail:'确认已过期'}}))
  await recognize(page)
  await page.getByRole('button',{name:'只看整件'}).click()
  await expect(page.getByRole('alert')).toBeVisible()
  expect(await page.evaluate(source=>fetch(source).then(r=>r.ok,()=>false),url)).toBe(false)
  await expect(page.getByAltText('待识别照片')).toHaveCount(0)
})
