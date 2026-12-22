-- Explicit task-owned storage only. Real installed modules and real downloaders.
package.path='/usr/share/mise-runtime/lib/?.lua;'..package.path
local s=require('system');local store=require('store');local tasks=require('tasks')
local request=s.json.parse(io.read('*a'));local root=assert(request.root)
assert(root:match('^/mnt/[^/]+/Configs/Runtime%-feedback%-%d+%-%d+$'))
local mode=assert(request.mode)
local catalog=assert(s.decode('/usr/share/mise-runtime/catalog.json'))
if mode=='initialize'then
 assert(not s.fs.lstat(root),'test root already exists')
 local ctx=store.open(root,true);require('network').refresh(ctx,true)
 s.write(root..'/.feedback-test-owned.json',{root=root,created=os.time()})
 local paths,recommended,details=require('storage-paths').discover(root)
 local own=assert(details[root]);assert(own.available and own.total_bytes>own.free_bytes and own.free_bytes>1073741824)
 print(s.json.stringify({passed=true,storage_paths=paths,storage_default=recommended,details=details}))
 return
end
assert(s.decode(root..'/.feedback-test-owned.json').root==root)
local ctx=store.open(root);ctx.share='/usr/share/mise-runtime';ctx.catalog=catalog;ctx.mise_bin='/usr/bin/mise';ctx.download_options={}
if mode=='start-download'then
 assert(request.source=='origin'or request.source=='ks-cli')
 local entry
 for _,e in ipairs(catalog.entries)do if e.id==request.entry then entry=e end end
 assert(entry and entry.arch==s.nixio.uname().machine)
 local artifact=entry.artifacts[1];assert(not s.fs.lstat(root..'/cache/'..artifact.sha256),'requires uncached download')
 local task=tasks.start(ctx,{entry=entry.id,instance=require('contract').instance_id(entry),source=request.source},function(c,t,work,log)
  tasks.phase(c,t,'download')
  -- Test-process-only pacing of the real curl command. Production code, URL,
  -- certificate validation and process journaling remain unchanged.
  if request.paced then
   assert(request.source=='origin')
   local run=s.run
   s.run=function(argv,options)
    if argv[1]=='curl'then table.insert(argv,2,'--limit-rate');table.insert(argv,3,'4M')end
    return run(argv,options)
   end
  end
  local file=require('artifacts').download(c,artifact,request.source,work,log)
  return {downloaded=true,sha256=s.sha(file,work),bytes=s.fs.stat(file).size}
 end)
 print(s.json.stringify({id=task.id,artifact=artifact,source=request.source}))
elseif mode=='observe'then
 local id=require('contract').key(request.id);local samples={};local last
 for _=1,request.samples or 250 do
  local t=assert(tasks.get(ctx,id));local p=require('download-progress').read(root..'/work/'..id)
  if p and (not last or p.received_bytes~=last.received_bytes or p.stage~=last.stage)then samples[#samples+1]=p;last=p end
  if t.status~='running'then
   assert(not p,'terminal download progress remains')
   print(s.json.stringify({id=id,status=t.status,samples=samples,result=t.result,error=t.error,lock_removed=not s.fs.lstat(root..'/.lock'),work_removed=not s.fs.lstat(root..'/work/'..id)}));return
  end
  s.nixio.nanosleep(0,100000000)
 end
 print(s.json.stringify({id=id,status=tasks.get(ctx,id).status,samples=samples}))
elseif mode=='cancel-after-data'then
 local id=require('contract').key(request.id);local seen
 for _=1,900 do
  local t=assert(tasks.get(ctx,id));assert(t.status=='running','download completed before cancellation')
  local p=require('download-progress').read(root..'/work/'..id)
  if p and p.received_bytes>0 then seen=p;break end
  s.nixio.nanosleep(0,100000000)
 end
 assert(seen,'no received bytes before cancellation deadline')
 local t=tasks.recover(ctx,id,true)
 assert(t.status=='canceled'and not s.fs.lstat(root..'/.lock')and not s.fs.lstat(root..'/work/'..id))
 assert(not require('download-progress').read(root..'/work/'..id))
 assert(#store.list(root..'/tasks/'..id..'/processes')==0)
 print(s.json.stringify({passed=true,id=id,observation=seen,status=t.status,lock_removed=true,work_removed=true,command_journals_cleared=true}))
elseif mode=='public-status'then
 print(s.json.stringify(require('status').read(ctx,catalog)))
else error('unknown test mode')end
