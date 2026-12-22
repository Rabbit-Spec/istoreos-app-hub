export type DownloadProgress={filename:string;source:'origin'|'ks-cli';stage:'download'|'verify';received_bytes:number;total_bytes?:number;average_bytes_per_second?:number}
export type StorageDetail={available:boolean;recommended?:boolean;reason?:string;mount?:string;filesystem?:string;free_bytes?:number;total_bytes?:number}
const positive=(n:unknown):n is number=>typeof n==='number'&&Number.isFinite(n)&&n>0
export function downloadProgress(value:unknown,status:string):DownloadProgress|undefined{
 if(status!=='running'||!value||typeof value!=='object')return
 const p=value as DownloadProgress
 if(typeof p.filename!=='string'||p.filename.length>160||!['origin','ks-cli'].includes(p.source)||!['download','verify'].includes(p.stage)||typeof p.received_bytes!=='number'||!Number.isFinite(p.received_bytes)||p.received_bytes<0)return
 return{filename:p.filename,source:p.source,stage:p.stage,received_bytes:p.received_bytes,
  total_bytes:positive(p.total_bytes)&&p.total_bytes>=p.received_bytes?p.total_bytes:undefined,
  average_bytes_per_second:p.stage==='download'&&positive(p.average_bytes_per_second)?p.average_bytes_per_second:undefined}
}
export function downloadPercent(p:DownloadProgress){return p.total_bytes?Math.min(100,Math.floor(p.received_bytes/p.total_bytes*100)):undefined}
export function bytesLabel(n:number|undefined){return n===undefined||!Number.isFinite(n)||n<0?'暂不可读':n>=1073741824?`${(n/1073741824).toFixed(1)} GiB`:n>=1048576?`${(n/1048576).toFixed(1)} MiB`:`${(n/1024).toFixed(1)} KiB`}
export function storageLabel(d:StorageDetail|undefined){
 if(!d)return '磁盘详情暂不可读'
 if(!d.available)return '目录离线或暂不可用；保存时将重新检查'
 return `${d.filesystem||'文件系统未知'} · 可用 ${bytesLabel(d.free_bytes)} / 总容量 ${bytesLabel(d.total_bytes)}${d.recommended?d.reason==='configured'?' · 跟随已配置目录':' · 默认候选':''}`
}
