import {expect, test} from '@playwright/test'
import {count,ids} from './catalog'

test.beforeEach(async({page})=>{
  await page.goto('/')
  await expect(page.locator('article')).toHaveCount(count)
})

test('featured artwork and archive stay in sync after quick keyboard navigation',async({page})=>{
  const next=page.getByRole('button',{name:'下一件精选'})
  await next.focus()
  for(const key of ['ArrowRight','ArrowRight','ArrowLeft'])await page.keyboard.press(key)
  await expect(page.locator('.hero h1')).toHaveText(['鹰形陶鼎'])
  // The outgoing image can outlive its title during the crossfade.
  const artwork=page.locator('.art img')
  await expect(artwork).toHaveCount(1)
  await expect(artwork).toHaveAttribute('data-id',ids.eagle)
  await page.getByRole('button',{name:'查看档案',exact:true}).click()
  await expect(page.locator('.facts > h2')).toHaveText('鹰形陶鼎')
  await page.keyboard.press('Escape')
  await expect(page.locator('.gold')).toBeFocused()
})

test('mobile filters, collection and comparison remain reachable in dark mode',async({page})=>{
  await page.setViewportSize({width:320,height:720})
  await page.emulateMedia({colorScheme:'dark',reducedMotion:'reduce'})
  const filters=page.getByRole('button',{name:'筛选',exact:true})
  await filters.click()
  const dynasty=page.getByLabel('按朝代筛选')
  await dynasty.selectOption('商')
  await page.getByLabel('按材质筛选').selectOption('青铜')
  const target=page.locator('[data-artifact="'+ids.houmuwu+'"]')
  await expect(target).toBeVisible()
  await page.locator('.filters').click()
  await expect(dynasty).toBeHidden()
  await page.getByRole('button',{name:'重置',exact:true}).click()
  await expect(page.locator('article')).toHaveCount(count)
  await target.locator('.favorite').click()
  await target.locator('.card-compare').click()
  await page.getByRole('button',{name:'我的收藏'}).click()
  await expect(page.locator('article')).toHaveCount(1)
  const tray=page.locator('.tray')
  await expect(tray).toBeInViewport()
  expect((await tray.boundingBox())!.y+(await tray.boundingBox())!.height).toBeLessThanOrEqual((await page.locator('nav').boundingBox())!.y)
  expect(await page.evaluate(()=>document.getAnimations().length)).toBe(0)
})

test('a detail can be selected using only the keyboard or two separate clicks',async({page})=>{
  await page.getByRole('button',{name:'查看档案',exact:true}).click()
  const image=page.locator('.photo-bounds img')
  await image.evaluate((el:HTMLImageElement)=>el.decode())
  await page.getByRole('button',{name:'圈选提问'}).click()
  await expect(page.locator('.photo-bounds')).toBeFocused()
  for(const key of ['ArrowLeft','Enter','ArrowRight','ArrowDown','Enter'])await page.keyboard.press(key)
  const preview=page.getByAltText('局部预览')
  await expect(preview).toBeVisible()
  await page.getByRole('button',{name:'重画'}).click()
  await expect(preview).toHaveCount(0)
  await image.click({position:{x:25,y:25}})
  await image.click({position:{x:110,y:95}})
  await expect(preview).toBeVisible()
})

test('home adapts to large text without overflowing or clipping controls',async({page})=>{
  await page.emulateMedia({reducedMotion:'reduce'})
  await page.evaluate(()=>{document.documentElement.style.fontSize='200%'})
  for(const width of [320,390,768,1080,1440]){
    await page.setViewportSize({width,height:860})
    expect(await page.evaluate(()=>document.documentElement.scrollWidth-innerWidth)).toBeLessThanOrEqual(0)
    for(const part of ['.navbar','nav','.hero-actions','.heading']){
      expect(await page.locator(part).evaluate(el=>el.scrollWidth-el.clientWidth)).toBeLessThanOrEqual(1)
    }
  }
})
