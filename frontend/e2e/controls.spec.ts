import {expect,test} from '@playwright/test'
import {count,ids} from './catalog'

test.beforeEach(async({page})=>{
  await page.goto('/')
  await expect(page.locator('article')).toHaveCount(count)
})

test('search waits for Chinese composition to finish and Escape clears it',async({page})=>{
  const search=page.getByRole('searchbox')
  const ime=await page.context().newCDPSession(page)
  const queries:string[]=[]
  page.on('request',request=>{
    const url=new URL(request.url())
    if(url.pathname==='/api/artifacts'&&url.searchParams.has('q'))queries.push(url.searchParams.get('q')!)
  })
  await search.focus()
  await ime.send('Input.imeSetComposition',{text:'ying',selectionStart:4,selectionEnd:4})
  await expect(search).toHaveValue('ying')
  await expect(page.getByRole('button',{name:'重置'})).toHaveCount(0)
  await expect(page.locator('article')).toHaveCount(count)
  await ime.send('Input.insertText',{text:'鹰形陶鼎'})
  await expect(page.locator('article')).toHaveCount(1)
  await expect(page.locator('article')).toHaveAttribute('data-artifact',ids.eagle)
  expect(queries).toEqual(['鹰形陶鼎'])
  await search.press('Escape')
  await expect(search).toHaveValue('')
  await expect(page.locator('article')).toHaveCount(count)
})

test('Enter validates custom minutes and plans for a cleared theme',async({page})=>{
  await page.getByRole('button',{name:'帮我规划'}).click()
  const theme=page.getByLabel('主题',{exact:true})
  await theme.selectOption('青铜器')
  await theme.selectOption({label:'全部馆藏'})
  const minutes=page.getByLabel('自定义分钟')
  await minutes.fill('1.5')
  await minutes.press('Enter')
  await expect(page.getByRole('alert')).toContainText('请输入大于 0 的整数分钟')
  await minutes.fill('8')
  await minutes.press('Enter')
  await expect(page.locator('.trip .section-name')).toHaveText('全部馆藏 还剩 8 分钟')
  await expect(page.locator('.trip .stop')).toHaveCount(2)
})
