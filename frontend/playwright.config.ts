import {defineConfig} from '@playwright/test'

const python=process.env.GUIDE_TEST_PYTHON ||
  (process.platform==='win32'?'.venv/Scripts/python.exe':'.venv/bin/python')
const baseURL='http://127.0.0.1:'+(process.env.GUIDE_TEST_PORT||'18765')
// Never send requests for the isolated local test server through an HTTP proxy.
process.env.NO_PROXY=[process.env.NO_PROXY,'127.0.0.1','localhost'].filter(Boolean).join(',')

export default defineConfig({
  testDir:'./e2e',
  workers:1,
  use:{baseURL, channel:process.env.GUIDE_TEST_BROWSER||undefined},
  webServer:{
    command:'"'+python+'" tests/browser_server.py',cwd:'..',
    url:baseURL+'/api/status',
    timeout:120000,
  }
})
