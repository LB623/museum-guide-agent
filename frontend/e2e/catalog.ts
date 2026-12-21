import {readFileSync} from 'node:fs'
import type {Page} from '@playwright/test'

export const full=process.env.GUIDE_TEST_FULL==='1'
export const catalog:{id:string,name:string,category:string}[]=
  JSON.parse(readFileSync('../data/catalog.json','utf8')).slice(0,full?undefined:8)
export const count=catalog.length
export const ids={
  siyang:'nmc-250991', houmuwu:'nmc-247255', basin:'nmc-247218', eagle:'nmc-247248',
  drum:'nmc-247253', dragon:'nmc-250793',
}

// Only the browser sees this flag. The test server remains keyless.
export async function enableMockChat(page:Page){
  await page.route('**/api/status',async route=>{
    const status=await (await route.fetch()).json()
    status.configured.chat=true
    await route.fulfill({json:status})
  })
}
