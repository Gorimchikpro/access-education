import {defineConfig} from 'vite'
import {readFileSync} from 'node:fs'

const path=(process.env.ACCESS_BASE||'').split('/').filter(Boolean).join('/')
export default defineConfig({
  base: path?'/'+path+'/':'/',
  plugins:[{
    name:'local-catalog',
    configureServer(server){
      const endpoint=server.config.base+'catalog.json'
      server.middlewares.use((request,response,next)=>{
        if(request.url?.split('?',1)[0]!==endpoint)return next()
        try{
          const catalog=readFileSync(new URL('./public/catalog.json',import.meta.url))
          response.setHeader('Content-Type','application/json; charset=utf-8')
          response.setHeader('Cache-Control','no-store')
          response.end(catalog)
        }catch{
          response.statusCode=503
          response.end()
        }
      })
    },
  }],
  server:{
    // The catalog is refreshed independently and fetched without a browser cache.
    // Watching its file on Windows can block the collector's atomic replacement.
    watch:{ignored:['**/public/catalog.json','**/public/.catalog.json-*.tmp']},
  },
})
