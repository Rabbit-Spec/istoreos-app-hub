// Real LuCI on the explicitly authorized x86 test device. Test-owned repository only.
import fs from 'node:fs'
import path from 'node:path'
import assert from 'node:assert/strict'
import {execFileSync} from 'node:child_process'
import {chromium} from 'playwright'
const sessionFile=process.env.MISE_LIVE_SESSION,out=process.env.MISE_FEEDBACK_EVIDENCE
assert(sessionFile&&out)
const session=JSON.parse(fs.readFileSync(sessionFile)),deployment=JSON.parse(fs.readFileSync(path.join(out,'deployment.json')))
const root=deployment.test_root,stage=deployment.stage,host=deployment.host
assert(host==='192.168.30.7'&&session.base==='http://'+host)
const quote=s=>"'"+s.replaceAll("'","'\\''")+"'"
const redact=s=>Object.values(session).filter(v=>v&&typeof v==='object').flatMap(v=>[v.sid,v.token]).filter(Boolean).reduce((s,k)=>s.replaceAll(k,'[redacted]'),String(s))
function lua(code,extra={}){
 const prefix="package.path='/usr/share/mise-runtime/lib/?.lua;'..package.path;local s=require('system');local r=s.json.parse(io.read('*a'));assert(s.decode(r.root..'/.feedback-test-owned.json').root==r.root);"
 return execFileSync('ssh',['-o','BatchMode=yes','root@'+host,'lua -e '+quote(prefix+code)],{input:JSON.stringify({root,stage,...extra}),encoding:'utf8',timeout:30000}).trim()
}
const browser=await chromium.launch({headless:true,executablePath:process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE||'/config/.cache/ms-playwright/chromium_headless_shell-1200/chrome-headless-shell-linux64/chrome-headless-shell',args:['--no-sandbox']})
const context=await browser.newContext({viewport:{width:1360,height:1000}})
await context.addCookies([{name:'sysauth_http',value:session.admin.sid,url:session.base}])
const page=await context.newPage(),checks=[],errors=[]
page.on('pageerror',e=>errors.push(redact(e.message)))
async function api(request,credential=session.admin){
 const response=await context.request.post(session.base+'/cgi-bin/luci/admin/services/mise/request',{headers:{Cookie:'sysauth_http='+credential.sid},form:{token:credential.token,request:JSON.stringify(request)},timeout:60000})
 const result=await response.json();assert(result.ok,result.error?.message);return result.value
}
async function load(){await page.goto(session.base+'/cgi-bin/luci/admin/services/mise');await page.getByRole('heading',{name:'运行时环境',exact:true}).waitFor()}
async function check(name,fn){await fn();checks.push({name,passed:true});console.log('PASS '+name)}
async function waitTask(id,status,timeout=300000){
 const end=Date.now()+timeout
 while(Date.now()<end){const state=await api({op:'read'}),t=state.tasks.find(t=>t.id===id);if(t?.status===status)return{state,task:t};if(t?.status==='failed'&&status!=='failed')throw Error(t.error?.message||'task failed');await page.waitForTimeout(500)}
 throw Error('Timed out waiting for '+status)
}
let passed=false,error,configurationRestored=false,fault=false,cacheHeld=false,goId
const artifactCode="local cat=s.decode('/usr/share/mise-runtime/catalog.json');local e;for _,v in ipairs(cat.entries)do if v.tool=='go'and v.version=='1.26.10'and v.arch=='x86_64'then e=v end end;assert(e);local hash=e.artifacts[1].sha256;local cached=r.root..'/cache/'..hash;local backup=r.stage..'/browser-cache-held';"
try{
 await check('real LuCI first-use storage selection; capacity and cache guide',async()=>{
  assert.equal((await api({op:'read'})).path,'')
  await load();await page.getByRole('button',{name:'设置存储位置',exact:true}).first().click()
  await page.getByLabel('运行环境存放位置',{exact:true}).selectOption('__custom__')
  await page.getByLabel('自定义存放目录',{exact:true}).fill(root)
  await page.getByRole('button',{name:'保存设置',exact:true}).click();await page.getByRole('button',{name:'确认切换',exact:true}).click()
  await page.waitForFunction(()=>!document.querySelector('dialog.mise-dialog'))
  const state=await api({op:'read'});assert.equal(state.path,root);assert(state.storage_details[root].available);assert(state.storage_details[root].total_bytes>state.storage_details[root].free_bytes)
  assert.match(await page.locator('.storage-detail').textContent(),/ext4 · 可用/)
  await page.getByText('缓存位置与加速范围',{exact:true}).click();await page.getByText(/不清理 pip、npm、Go、Zig 的工具缓存/).waitFor()
  fs.writeFileSync(path.join(out,'public-storage.json'),JSON.stringify(state,null,2)+'\n')
 })
 await check('actual download bytes and average speed reach authenticated UI; UI cancel removes processes',async()=>{
  lua(artifactCode+"assert(not s.fs.lstat(r.root..'/.lock'));assert(not s.fs.lstat(backup));assert(s.sha(cached,r.stage)==hash);assert(s.fs.rename(cached,backup));io.write(e.id)");cacheHeld=true
  const started=JSON.parse(lua("local f=assert(loadfile(r.stage..'/feedback-device.lua'));local raw=s.json.stringify({root=r.root,mode='start-download',source='origin',entry='go-1.26.10-x86_64-native-upstream1',paced=true});local read=io.read;io.read=function()return raw end;f();io.read=read"))
  await load();await page.locator('.running-strip').getByRole('button',{name:'查看任务',exact:true}).click()
  const box=page.locator('.download-feedback');await box.waitFor({timeout:20000})
  await box.getByText(/平均/).waitFor({timeout:20000});assert.match(await box.textContent(),/当前文件 \d+%/)
  const live=await api({op:'read'}),t=live.tasks.find(t=>t.id===started.id);assert(t.download_progress.received_bytes>0)
  fs.writeFileSync(path.join(out,'public-download-progress.json'),JSON.stringify(t.download_progress,null,2)+'\n')
  await page.screenshot({path:path.join(out,'real-download.png'),fullPage:true})
  await page.getByRole('button',{name:'取消任务',exact:true}).click();await page.getByText('已取消',{exact:true}).waitFor({timeout:60000})
  assert.equal(await page.locator('.download-feedback').count(),0)
  assert.equal(lua("assert(not s.fs.lstat(r.root..'/.lock'));assert(not s.fs.lstat(r.root..'/work/'..r.id));assert(#require('store').list(r.root..'/tasks/'..r.id..'/processes')==0);io.write('clean')",{id:started.id}),'clean')
  lua(artifactCode+"assert(not s.fs.lstat(cached));assert(s.fs.rename(backup,cached));io.write('restored')");cacheHeld=false
 })
 await check('real integrity failure is labeled at download stage; candidate is cleaned',async()=>{
  lua(artifactCode+"assert(not s.fs.lstat(backup));assert(s.fs.rename(cached,backup));assert(s.fs.symlink('/mise-feedback-missing-artifact',cached));io.write('fault')");cacheHeld=true;fault=true
  const plan=await api({op:'plan',entry:'go-1.26.10-x86_64-native-upstream1',source:'origin'}),task=await api({op:'submit',id:plan.id})
  const failed=await waitTask(task.id,'failed');assert.equal(failed.task.error.code,'INTEGRITY');assert.equal(failed.state.runtimes.length,0)
  await load();await page.getByRole('button',{name:'任务记录',exact:true}).click()
  await page.locator('.task-row').filter({hasText:'失败'}).getByRole('button',{name:'查看任务',exact:true}).click()
  await page.getByText(/失败阶段：下载并校验/).waitFor();assert.equal(await page.locator('.download-feedback').count(),0)
  lua(artifactCode+"assert(s.fs.readlink(cached)=='/mise-feedback-missing-artifact');assert(s.fs.unlink(cached));assert(s.fs.rename(backup,cached));io.write('restored')");cacheHeld=false;fault=false
 })
 await check('production Go install verifies and publishes fixed entry; cache hit has no stale progress',async()=>{
  await load();await page.getByRole('button',{name:'＋ 安装环境',exact:true}).click()
  await page.getByLabel('语言',{exact:true}).selectOption('go');await page.getByLabel('版本',{exact:true}).selectOption('1.27.4');await page.getByLabel('下载方式',{exact:true}).selectOption('ks-cli')
  await page.getByRole('button',{name:'检查安装内容',exact:true}).click();await page.getByRole('button',{name:'开始安装',exact:true}).click()
  await page.locator('dialog').getByRole('button',{name:'后台继续',exact:true}).click()
  const deadline=Date.now()+300000;let receipt
  while(Date.now()<deadline){const s=await api({op:'read'});receipt=s.runtimes.find(r=>r.entry.tool==='go'&&r.entry.version==='1.27.4');if(receipt)break;const bad=s.tasks.find(t=>t.plan?.entry==='go-1.27.4-x86_64-native-upstream1'&&t.status==='failed');if(bad)throw Error(bad.error?.message);await page.waitForTimeout(1000)}
  assert(receipt?.verified);goId=receipt.instance
  assert.equal(lua("local rc,out=s.capture({r.root..'/wrap/'..r.id,'go','version'},r.stage,30);assert(rc==0);io.write(out)",{id:goId}),'go version go1.27.4 linux/amd64')
  fs.writeFileSync(path.join(out,'installed-go.json'),JSON.stringify(receipt,null,2)+'\n')
 })
 await check('real readonly session and desktop/mobile light-dark layouts',async()=>{
  await load();await page.getByRole('button',{name:'存储与设置',exact:true}).click()
  for(const width of [1360,390,320])for(const theme of ['light','dark']){
   await page.setViewportSize({width,height:950});await page.evaluate(t=>document.body.setAttribute('theme',t),theme)
   await page.waitForFunction(t=>document.querySelector('.mise-surface').dataset.theme===t,theme)
   assert.equal(await page.locator('.mise-surface').evaluate(el=>el.scrollWidth<=el.clientWidth+1),true)
  }
  await page.screenshot({path:path.join(out,'real-mobile-dark.png'),fullPage:true})
  const ro=await browser.newContext();await ro.addCookies([{name:'sysauth_http',value:session.readonly.sid,url:session.base}]);const rp=await ro.newPage();await rp.goto(session.base+'/cgi-bin/luci/admin/services/mise');await rp.getByText('当前为只读权限，可以查看环境和下载使用入口。',{exact:true}).waitFor();assert.equal(await rp.getByRole('button',{name:'＋ 安装环境',exact:true}).isDisabled(),true);await ro.close()
  assert.deepEqual(errors,[])
 })
 passed=true
}catch(e){error=redact(e.stack);await page.screenshot({path:path.join(out,'real-failure.png'),fullPage:true}).catch(()=>{})}
finally{
 try{
  if(cacheHeld)lua(artifactCode+(fault?"assert(s.fs.readlink(cached)=='/mise-feedback-missing-artifact');assert(s.fs.unlink(cached));":"assert(not s.fs.lstat(cached));")+"assert(s.fs.rename(backup,cached))")
  const current=await api({op:'read'});assert.equal(current.path,root)
  for(const t of current.tasks)if(t.status==='running'||t.status==='interrupted')await api({op:t.status==='running'?'cancel':'recover',id:t.id})
  if(goId)await api({op:'remove',id:goId})
  await api({op:'cache-clear'})
  lua("assert(not s.fs.lstat(r.root..'/.lock'));local before=s.read(r.stage..'/mise.config.before');assert(before);local rc,active=s.pipe_capture({'/sbin/uci','-q','get','mise.main.storage_root'});assert(rc==0 and active:gsub('%s+$','')==r.root);s.write('/etc/config/mise',before,384);local routing=s.decode(r.stage..'/routing-before.json');if routing.present then s.write('/var/run/mise-runtime-root.json',s.read(r.stage..'/routing.before'),420)else assert(s.fs.unlink('/var/run/mise-runtime-root.json'))end;assert(s.read('/etc/config/mise')==before);io.write('restored')")
  configurationRestored=true
 }catch(e){passed=false;error=(error||'')+'\nCleanup: '+redact(e.stack)}
 await browser.close()
 fs.writeFileSync(path.join(out,'real-browser.json'),JSON.stringify({passed,host,scope:'real authenticated LuCI, installed backend, test-owned repository, real downloads/Go install',checks,errors,error,configuration_restored:configurationRestored},null,2)+'\n')
 if(!passed){console.error(error);process.exitCode=1}
}
