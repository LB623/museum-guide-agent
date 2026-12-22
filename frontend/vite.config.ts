import { fileURLToPath } from 'node:url'
import {defineConfig} from 'vite'
import vue from '@vitejs/plugin-vue'
import tailwind from '@tailwindcss/vite'

const api = 'http://127.0.0.1:8765'
export default defineConfig({
  plugins:[vue(),tailwind()],
  resolve:{alias:{'@':fileURLToPath(new URL('./src',import.meta.url))}},
  server:{host:'127.0.0.1',proxy:{'/api':api,'/nmc':api}},
})
