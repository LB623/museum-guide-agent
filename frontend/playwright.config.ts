import {defineConfig} from '@playwright/test'

const python=process.env.GUIDE_TEST_PYTHON ||
  (process.platform==='win32'?'.venv/Scripts/python.exe':'.venv/bin/python')
const baseURL='http://127.0.0.1:18765'

export default defineConfig({
  testDir:'./e2e',
  workers:1,
  use:{baseURL, channel:process.env.GUIDE_TEST_BROWSER||undefined},
  webServer:{
    command:'"'+python+'" tests/browser_server.py',cwd:'..',
    url:baseURL+'/api/status',
    timeout:60000,
  }
})
