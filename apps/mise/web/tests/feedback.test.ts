import {test} from 'node:test'
import assert from 'node:assert/strict'
import {downloadProgress,downloadPercent,bytesLabel,storageLabel} from '../src/live/feedback.ts'
import {LiveService} from '../src/live/service.ts'

const progress={filename:'runtime.tar.gz',source:'origin',stage:'download',received_bytes:2048,total_bytes:4096,average_bytes_per_second:512}
test('bytes, percent and average speed describe one running file',()=>{
 const p=downloadProgress(progress,'running')!;assert.equal(downloadPercent(p),50);assert.equal(p.average_bytes_per_second,512)
 assert.equal(bytesLabel(1073741824),'1.0 GiB');assert.equal(bytesLabel(1048576),'1.0 MiB')
})
test('unknown or inconsistent total stays indeterminate; verify has no download speed',()=>{
 assert.equal(downloadPercent(downloadProgress({...progress,total_bytes:undefined},'running')!),undefined)
 assert.equal(downloadProgress({...progress,total_bytes:100},'running')!.total_bytes,undefined)
 assert.equal(downloadProgress({...progress,stage:'verify'},'running')!.average_bytes_per_second,undefined)
 for(const p of [null,{}, {...progress,received_bytes:-1},{...progress,received_bytes:NaN},{...progress,source:'mirror'}])assert.equal(downloadProgress(p,'running'),undefined)
})
test('stale progress is hidden in all nonrunning states',()=>{
 for(const s of ['success','failed','canceled','interrupted'])assert.equal(downloadProgress(progress,s),undefined)
})
test('disk details distinguish unavailable and old backend data without inventing capacity',()=>{
 assert.equal(storageLabel(undefined),'磁盘详情暂不可读')
 assert.match(storageLabel({available:false}),/离线/)
 assert.equal(storageLabel({available:true,filesystem:'ext4',free_bytes:1073741824,total_bytes:8589934592,recommended:true,reason:'configured'}),'ext4 · 可用 1.0 GiB / 总容量 8.0 GiB · 跟随已配置目录')
 assert.match(storageLabel({available:true}),/暂不可读/)
})
test('production service tolerates legacy read payload and exposes optional observations',{concurrency:false},async()=>{
 const old=globalThis.fetch
 const raw={arch:'x86_64',revision:1,path:'/mnt/data/Runtime',online:true,storage_paths:['/mnt/data/Runtime'],storage_default:'/mnt/data/Runtime',free_bytes:1024,cache_bytes:0,runtimes:[],libraries:[],tasks:[],measurements:{},library_references:{},defaults:{},defaults_known:{},default_pins:{},default_paths:{},default_library:'glibc-test',capabilities:{},warnings:[]}
 let value:Record<string,unknown>=raw
 globalThis.fetch=async(_url,options)=>{const req=JSON.parse(new URLSearchParams(options!.body as URLSearchParams).get('request')!);return new Response(JSON.stringify({schema_version:1,ok:true,value:req.op==='catalog'?{entries:[]}:value}),{headers:{'content-type':'application/json'}})}
 try{
  const service=new LiveService('/request','test',true),state=await service.read()
  assert.deepEqual(state.storagePaths,['/mnt/data/Runtime']);assert.equal(state.storageDetails,undefined)
  value={...raw,storage_details:{'/mnt/data/Runtime':{available:true,free_bytes:1024}},tasks:[{id:'task-test',status:'running',phase:'download',started:1,download_progress:progress}]}
  const next=await service.read();assert.equal(next.tasks[0].downloadProgress!.received_bytes,2048);assert.equal(next.storageDetails!['/mnt/data/Runtime'].free_bytes,1024)
  value={...value,tasks:[{id:'task-test',status:'failed',phase:'extract',started:1,download_progress:progress,error:{message:'fixture failure'}}]}
  const failed=(await service.read()).tasks[0];assert.equal(failed.downloadProgress,undefined);assert.equal(failed.failedPhase,3);assert.equal(failed.result,'fixture failure')
 }finally{globalThis.fetch=old}
})
