import { fileURLToPath, URL } from 'node:url'
import { readFile } from 'node:fs/promises'

import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import vueDevTools from 'vite-plugin-vue-devtools'

import AutoImport from 'unplugin-auto-import/vite'
import Components from 'unplugin-vue-components/vite'
import { ElementPlusResolver } from 'unplugin-vue-components/resolvers'

// https://vite.dev/config/
export default defineConfig(({ mode }) => ({
  envDir: fileURLToPath(new URL('..', import.meta.url)),
  envPrefix: mode === 'development' ? ['VITE_API_BASE_URL', 'VITE_DEV_SEED_PASSWORD'] : 'VITE_API_BASE_URL',
  server: {
    host: '0.0.0.0',
    fs: {
      allow: [fileURLToPath(new URL('.', import.meta.url))],
    },
  },
  preview: { host: '0.0.0.0' },
  plugins: [
    {
      name: 'zzmes-table-dictionary',
      apply: 'serve',
      resolveId(id) {
        if (id === 'virtual:table-dictionary') return '\0' + id
      },
      async load(id) {
        if (id !== '\0virtual:table-dictionary') return
        const path = fileURLToPath(new URL('../docs/ZZMES 数据库设计.md', import.meta.url))
        this.addWatchFile(path)
        const source = await readFile(path, 'utf8')
        // 仅向开发样例提供数据字典的表头、字段及结构定义。
        const tables = source.split(/^## (?=\d+ )/m).filter(section => /^1[0-7] /.test(section))
          .map(section => section.split(/\r?\n/).filter((line, i) => !i || /^(### |\| `|\w+ +(?:PRIMARY KEY|UNIQUE|CHECK|FOREIGN KEY)|CREATE )/.test(line)).join('\n'))
        return 'export default ' + JSON.stringify(tables)
      },
    },
    vue(),
    ...(mode === 'development' ? [vueDevTools()] : []),
    
    AutoImport({
      resolvers: [ElementPlusResolver()],
    }),
    Components({
      resolvers: [ElementPlusResolver()],
    }),
  ],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url))
    },
  },
}))
