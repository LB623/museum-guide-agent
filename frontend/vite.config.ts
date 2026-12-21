import {defineConfig} from 'vite'
import vue from '@vitejs/plugin-vue'
import tailwind from '@tailwindcss/vite'

const api = 'http://127.0.0.1:8765'
export default defineConfig({
  plugins:[vue(),tailwind()],
  server:{host:'127.0.0.1',proxy:{'/api':api,'/images':api,'/eval/supplement':api}},
})
