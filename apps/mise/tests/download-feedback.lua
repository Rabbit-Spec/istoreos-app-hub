-- Public artifact download and observation behavior; no network or firmware.
package.path=arg[1]..'/?.lua;'..package.path
local now=1000;local oldtime=os.time;os.time=function()return now end
local files,content={},{}
local root,work='/mnt/test','/mnt/test/work/task-test'
local digest=string.rep('a',64)
local system={fs={}}
local writes=0
function system.fs.lstat(p)return files[p]end
function system.fs.unlink(p)files[p]=nil;content[p]=nil;return true end
function system.fs.rename(p,q)files[q]=files[p];files[p]=nil;return true end
function system.decode(p)return content[p]end
function system.write(p,v)writes=writes+1;files[p]={type='reg',size=200};content[p]=v end
function system.mkdir(p)files[p]={type='dir'}end
function system.need(ok,_,message)assert(ok,message)end
function system.sha(p)
 if p==work..'/download.part'then assert(require('download-progress').read(work).stage=='verify')end
 return digest
end
package.loaded.system=system
system.mkdir(work)
local progress=require('download-progress')
local artifacts=require('artifacts')
local artifact={url='https://example.org/releases/runtime.tar.gz?download=1',sha256=digest,format='tar.gz',strip=1,bytes=4096}
local source
function system.run(argv)
 assert(argv[1]==(source=='origin'and'curl'or'/usr/bin/ks-cli'))
 local p=progress.read(work);assert(p and p.received_bytes==0 and p.filename=='runtime.tar.gz'and p.source==source)
 files[work..'/download.part']={type='reg',size=2048};now=now+4
 local count=writes
 p=progress.read(work);assert(p.received_bytes==2048 and p.average_bytes_per_second==512)
 assert(p.total_bytes==artifact.bytes)
 for _=1,20 do assert(progress.read(work))end
 assert(writes==count,'progress polling must not write state')
 files[work..'/download.part'].size=4096
 return 0
end
for _,mode in ipairs({'origin','ks-cli'})do
 source=mode
 system.fs.unlink(root..'/cache/'..digest)
 assert(artifacts.download({root=root},artifact,source,work,'log')==root..'/cache/'..digest)
 assert(not progress.read(work),'completed download must clear observation')
end
-- Verified cache hit must not expose an old download observation.
progress.mark(work,artifact,'origin')
assert(artifacts.download({root=root},artifact,'origin',work,'log')==root..'/cache/'..digest)
assert(not progress.read(work))
artifact.bytes=nil
source='origin';system.fs.unlink(root..'/cache/'..digest)
assert(artifacts.download({root=root},artifact,source,work,'log'))
assert(not progress.read(work))
progress.mark(work,artifact,'origin')
files[work..'/download.part']={type='reg',size=1024}
assert(progress.read(work).total_bytes==nil)
artifact.bytes=512;progress.mark(work,artifact,'origin')
assert(progress.read(work).total_bytes==nil,'unexpected sizes must not claim a percentage')
files[work..'/download.part'].type='lnk';assert(not progress.read(work))
files[work..'/download.part']=nil
files[work..'/download-progress.json'].size=5000;assert(not progress.read(work))
progress.clear(work)
progress.mark(work,artifact,'origin')
local decode=system.decode;local reads=0
system.decode=function(p)
 reads=reads+1
 if reads==2 then return{sha256=string.rep('b',64)}end
 return decode(p)
end
assert(not progress.read(work),'a read straddling two downloads must not mix their progress')
system.decode=decode;progress.clear(work)
local write=system.write;system.write=function()error('telemetry disk unavailable')end
system.fs.unlink(root..'/cache/'..digest)
function system.run()files[work..'/download.part']={type='reg',size=4096};return 0 end
function system.sha()return digest end
assert(artifacts.download({root=root},artifact,'origin',work,'log'),'observation failure must not fail download')
system.write=write;os.time=oldtime
print('PASS download observations: origin/ks-cli, bytes, speed, unknown total, cache, completion, corrupt metadata, read-only polling and write failure')
