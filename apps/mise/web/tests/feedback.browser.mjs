// Local production bundle + fixture HTTP backend. Does not claim device/network acceptance.
import fs from 'node:fs'
import path from 'node:path'
import http from 'node:http'
import {fileURLToPath} from 'node:url'
import assert from 'node:assert/strict'
import {chromium} from 'playwright'
const app=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../..')
const assets=path.join(app,'luci-app-mise/htdocs/luci-static/resources/mise')
const evidence=process.env.MISE_FEEDBACK_EVIDENCE
assert(evidence,'Explicit evidence directory is required');fs.mkdirSync(evidence,{recursive:true})
const catalog=JSON.parse(fs.readFileSync(path.join(app,'mise-runtime/files/catalog.json')))
const entry=catalog.entries.find(e=>e.tool==='node'&&e.arch==='x86_64'&&e.availability==='available')
const root='/mnt/data/Configs/Runtime',other='/mnt/other/Configs/Runtime'
const progress={filename:'runtime.tar.xz',source:'origin',stage:'download',received_bytes:2097152,total_bytes:4194304,average_bytes_per_second:524288}
const task={id:'task-feedback',started:1,status:'running',phase:'download',plan:{entry:entry.id,instance:'test-instance',source:'origin'},logs:['fixture download log'],download_progress:progress}
function fixture(){return{schema_version:1,revision:1,arch:'x86_64',path:root,managed_home:root+'/home',online:true,storage_paths:[root,other],storage_default:root,storage_locked:false,storage_details:{[root]:{available:true,recommended:true,reason:'configured',mount:'/mnt/data',filesystem:'ext4',free_bytes:8589934592,total_bytes:17179869184},[other]:{available:false,reason:'unavailable'}},free_bytes:8589934592,cache_bytes:4096,acceleration:false,gateway:true,runtimes:[],libraries:[],tasks:[structuredClone(task)],measurements:{},library_references:{},defaults:{},defaults_known:{},default_pins:{},default_paths:{},default_library:'glibc-test',capabilities:{node:{enabled:true}},warnings:[]}}
let state=fixture(),writable=true,requests=[]
const server=http.createServer(async(req,res)=>{
 try{
  if(req.url==='/request'){
   let data='';for await(const chunk of req)data+=chunk
   const request=JSON.parse(new URLSearchParams(data).get('request'));requests.push(request.op)
   let value
   if(request.op==='catalog')value={entries:catalog.entries}
   else if(request.op==='read')value=state
   else if(request.op==='cancel'&&writable){state.tasks[0].status='canceled';delete state.tasks[0].download_progress;value={id:task.id}}
   else throw Error('Unexpected mutation: '+request.op)
   res.setHeader('content-type','application/json');res.end(JSON.stringify({schema_version:1,ok:true,value}));return
  }
  if(req.url==='/app.js'||req.url==='/style.css'){
   res.setHeader('content-type',req.url.endsWith('.js')?'text/javascript':'text/css');res.end(fs.readFileSync(path.join(assets,req.url.slice(1))));return
  }
  res.setHeader('content-type','text/html');res.end(`<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><link rel="stylesheet" href="/style.css"><div id="mise-app" class="mise-surface" data-endpoint="/request" data-token="fixture" data-writable="${writable?'1':'0'}"></div><script type="module" src="/app.js"></script>`)
 }catch(e){res.statusCode=500;res.end(String(e))}
})
await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve))
const browser=await chromium.launch({headless:true,executablePath:process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE||'/config/.cache/ms-playwright/chromium_headless_shell-1200/chrome-headless-shell-linux64/chrome-headless-shell',args:['--no-sandbox']})
const page=await browser.newPage({viewport:{width:1280,height:900}}),errors=[],checks=[]
page.on('pageerror',e=>errors.push(e.message))
const url=`http://127.0.0.1:${server.address().port}`
async function load(){await page.goto(url);await page.getByRole('heading',{name:'运行时环境',exact:true}).waitFor()}
async function openTask(){await page.getByRole('button',{name:'查看任务',exact:true}).first().click();await page.locator('dialog').waitFor()}
async function check(name,fn){await fn();checks.push({name,passed:true});console.log('PASS '+name)}
let passed=false,error
try{
 await check('production bundle renders bytes/percent/average speed; opening page is read-only',async()=>{
  await load();await openTask();const box=page.locator('.download-feedback')
  await box.getByText(/当前文件 50%/).waitFor();assert.match(await box.textContent(),/平均 512.0 KiB\/s/)
  assert.equal(await box.locator('progress').getAttribute('value'),'50')
  assert.ok(requests.every(op=>['catalog','read'].includes(op)))
 })
 await check('unknown total is indeterminate; verification does not imply installation completed',async()=>{
  delete state.tasks[0].download_progress.total_bytes;await load();await openTask()
  assert.equal(await page.locator('progress').getAttribute('value'),null)
  assert.ok(!(await page.locator('.download-feedback').textContent()).includes('%'))
  state.tasks[0].download_progress.stage='verify';await load();await openTask()
  await page.getByText(/下载结束，校验通过后继续安装/).waitFor();assert.equal(await page.locator('progress').count(),0)
 })
 await check('cancel action clears progress and preserves a terminal task',async()=>{
  state=fixture();await load();await openTask();await page.getByRole('button',{name:'取消任务',exact:true}).click()
  await page.getByText('已取消',{exact:true}).waitFor();assert.equal(await page.locator('.download-feedback').count(),0)
  assert.equal(state.tasks[0].status,'canceled');assert.ok(requests.includes('cancel'))
 })
 await check('failure shows actual failed stage and offers explicit recheck',async()=>{
  state=fixture();state.tasks[0].status='failed';state.tasks[0].phase='extract';state.tasks[0].error={message:'fixture archive failure'}
  await load();await page.getByRole('button',{name:'任务记录',exact:true}).click();await openTask()
  await page.getByText(/失败阶段：解包环境/).waitFor();assert.equal(await page.locator('.download-feedback').count(),0)
  assert.equal(await page.getByRole('button',{name:'重新检查',exact:true}).isEnabled(),true)
 })
 await check('disk metadata and cache scope render; selected disk is unchanged',async()=>{
  state=fixture();state.tasks=[];await load();await page.getByRole('button',{name:'存储与设置',exact:true}).click()
  assert.equal(await page.getByLabel('运行环境存放位置',{exact:true}).inputValue(),root)
  await page.locator('.storage-detail').getByText(/ext4 · 可用 8.0 GiB \/ 总容量 16.0 GiB · 跟随已配置目录/).waitFor()
  await page.getByText('缓存位置与加速范围',{exact:true}).click();await page.getByText(/不清理 pip、npm、Go、Zig 的工具缓存/).waitFor()
  assert.match(await page.locator('option').filter({hasText:other}).textContent(),/离线或暂不可用/)
 })
 await check('legacy backend remains usable without new optional fields',async()=>{
  delete state.storage_details;await load();await page.getByRole('button',{name:'存储与设置',exact:true}).click()
  assert.equal(await page.getByLabel('运行环境存放位置',{exact:true}).inputValue(),root)
  await page.locator('.storage-detail').getByText('磁盘详情暂不可读',{exact:true}).waitFor()
 })
 await check('read-only session cannot cancel; mobile light/dark layout has no horizontal overflow',async()=>{
  state=fixture();writable=false;await load();await openTask()
  assert.equal(await page.getByRole('button',{name:'取消任务',exact:true}).isDisabled(),true)
  for(const width of [1280,390,320])for(const theme of ['light','dark']){
   await page.setViewportSize({width,height:900});await page.evaluate(t=>document.body.setAttribute('theme',t),theme)
   await page.waitForFunction(t=>document.getElementById('mise-app').dataset.theme===t,theme)
   assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),true)
   assert.equal(await page.locator('dialog').evaluate(el=>el.scrollWidth<=el.clientWidth+1),true)
  }
  await page.screenshot({path:path.join(evidence,'feedback-mobile-dark.png'),fullPage:true})
  assert.deepEqual(errors,[])
 })
 passed=true
}catch(e){error=e.stack;await page.screenshot({path:path.join(evidence,'feedback-failure.png'),fullPage:true})}
finally{
 await browser.close();await new Promise(resolve=>server.close(resolve))
 fs.writeFileSync(path.join(evidence,'feedback-browser.json'),JSON.stringify({passed,scope:'local production bundle with fixture HTTP backend; not real device acceptance',checks,errors,error},null,2)+'\n')
 if(!passed){console.error(error);process.exitCode=1}
}
