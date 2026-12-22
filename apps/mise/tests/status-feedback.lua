package.path=arg[1]..'/?.lua;'..package.path
local t={id='task-test',started=1,status='running',phase='download'}
local samples=0
package.loaded.system={
 pipe_capture=function()return 1,''end,
 nixio={uname=function()return{machine='x86_64'}end},
 fs={lstat=function()return nil end},
 decode=function()return nil end,
 alive=function()return true end
}
package.loaded.store={list=function(p)return p=='/mnt/test/tasks'and{'task-test'}or{}end,state=function()return{revision=1}end}
package.loaded.tasks={get=function()local c={};for k,v in pairs(t)do c[k]=v end;return c end}
package.loaded.wire={array=function(v)return v or{}end,null={}}
package.loaded['storage-paths']={discover=function()return{'/mnt/test'},'/mnt/test',{['/mnt/test']={available=true}}end}
package.loaded.adapters={enabled={node=true}}
package.loaded.libraries={definition=function()return{id='lib-test'}end}
package.loaded.defaults={read=function()return{known={},pins={},paths={},values={}}end}
package.loaded['download-progress']={read=function()samples=samples+1;return{received_bytes=200}end}
local status=require('status')
local ctx={root='/mnt/test',storage={free_bytes=200,free_inodes=10}}
local catalog={revision='test'}
local r=status.read(ctx,catalog)
assert(r.tasks[1].download_progress.received_bytes==200)
assert(r.storage_details['/mnt/test'].available)
assert(not t.download_progress,'read response must not persist progress to task')
for _,state in ipairs({'success','failed','canceled','interrupted'})do
 t.status=state;t.download_progress={received_bytes=99}
 assert(not status.read(ctx,catalog).tasks[1].download_progress)
end
t.status='running';package.loaded.system.alive=function()return false end
assert(status.read(ctx,catalog).tasks[1].status=='interrupted')
assert(samples==1,'terminal or interrupted tasks must not sample active progress')
print('PASS public status: optional disk details; progress only for live running tasks, no task mutation')
