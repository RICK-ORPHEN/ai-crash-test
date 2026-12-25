#!/usr/bin/env node
// Breaks one input of a file-based job, in a copy, and shows what the output file says afterwards.
//   node crash.mjs --work <folder> --input <file> --output <file> [--mode garbled,empty,missing] [--json] -- <command...>
// --input and --output are relative to --work. The command runs inside the copy.
// The copy is not a sandbox: a job that sends mail, calls an API or uses absolute paths still does so.
import {spawnSync} from 'node:child_process'
import {createHash} from 'node:crypto'
import {cpSync,existsSync,lstatSync,mkdtempSync,readdirSync,readFileSync,readlinkSync,realpathSync,rmSync,statSync,unlinkSync,writeFileSync} from 'node:fs'
import {tmpdir} from 'node:os'
import {isAbsolute,join,relative,resolve,sep} from 'node:path'
import {pathToFileURL} from 'node:url'

export const MODES=['garbled','empty','missing']
const MAX_BYTES=300e6
const inside=(root,p)=>{const r=relative(root,p);return r!==''&&r!=='..'&&!r.startsWith('..'+sep)&&!isAbsolute(r)}

// Every file with its size and content hash, so a change to the original is noticed.
function snapshot(root){
 const out=new Map();let bytes=0
 const walk=d=>{
  for(const n of readdirSync(d).sort()){
   if(n==='.git')continue
   const p=join(d,n),s=lstatSync(p)
   if(s.isSymbolicLink()){
    // An absolute link inside the copy would still point at the original file.
    if(isAbsolute(readlinkSync(p))||!existsSync(p)||!inside(root,realpathSync(p)))throw Error('Link leaves the work folder: '+relative(root,p)+'. Choose a folder without it.')
    out.set(relative(root,p),'link')
   }else if(s.isDirectory())walk(p)
   else if(s.isFile()){
    bytes+=s.size
    if(bytes>MAX_BYTES)throw Error('The work folder is larger than 300 MB. Choose a smaller one.')
    out.set(relative(root,p),createHash('sha256').update(readFileSync(p)).digest('hex'))
   }
  }
 }
 walk(root)
 return out
}
export function changedFiles(a,b){
 return [...new Set([...a.keys(),...b.keys()])].filter(k=>a.get(k)!==b.get(k)).sort()
}

export function breakFile(path,mode){
 if(mode==='missing')return unlinkSync(path)
 if(mode==='empty')return writeFileSync(path,'')
 // Keep the first half, then bytes that are not valid UTF-8, as after an interrupted copy.
 const b=readFileSync(path)
 writeFileSync(path,Buffer.concat([b.subarray(0,Math.floor(b.length/2)),Buffer.from([0x0a,0xc3,0x28,0xff,0xfe,0x00,0x0a])]))
}

function run(command,cwd,timeout){
 const p=spawnSync(command[0],command.slice(1),{cwd,encoding:'utf8',timeout})
 if(p.error?.code==='ENOENT')throw Error('Command not found: '+command[0])
 return {exit:p.status,timedOut:p.error?.code==='ETIMEDOUT',stderr:(p.stderr||'').trim().slice(-300)}
}
const read=p=>existsSync(p)&&statSync(p).isFile()?readFileSync(p):null

export function crash({work,input,output,command,modes=MODES,timeout=60000}){
 if(!work||!input||!output||!command?.length)throw Error('Needs --work, --input, --output and a command after --')
 for(const m of modes)if(!MODES.includes(m))throw Error('Unknown mode: '+m)
 const root=realpathSync(resolve(work))
 for(const [n,p] of [['--input',input],['--output',output]])
  if(isAbsolute(p)||!inside(root,resolve(root,p)))throw Error(n+' must be a path inside --work')
 if(resolve(root,input)===resolve(root,output))throw Error('--input and --output are the same file')
 if(!read(join(root,input)))throw Error('No such input file: '+input)
 // An absolute path to the original would make the run read or write the real files.
 const roots=[root,resolve(work)]
 if(command.some(a=>roots.some(r=>a.includes(r))))throw Error('The command names the original folder. Use paths relative to --work.')
 const before=snapshot(root)
 const results=[]
 for(const mode of modes){
  const box=mkdtempSync(join(tmpdir(),'crash-'))
  try{
   const dir=join(box,'work')
   cpSync(root,dir,{recursive:true,verbatimSymlinks:true,filter:s=>s===root||!relative(root,s).split(sep).includes('.git')})
   const out=join(dir,output)
   if(existsSync(out))unlinkSync(out)
   const good=run(command,dir,timeout),first=read(out)
   if(good.exit!==0||!first)throw Error('The job does not finish cleanly on good input (exit '+good.exit+(first?'':', no output file')+'). '+good.stderr)
   breakFile(join(dir,input),mode)
   const bad=run(command,dir,timeout),second=read(out)
   const file=second===null?'gone':second.equals(first)?'unchanged':'rewritten'
   results.push({mode,exit:bad.exit,timedOut:bad.timedOut,file,stderr:bad.stderr,before:first.toString('utf8').slice(0,4000),after:second===null?null:second.toString('utf8').slice(0,4000)})
  }finally{rmSync(box,{recursive:true,force:true})}
 }
 return {input,output,results,originalChanged:changedFiles(before,snapshot(root))}
}

const SAYS={
 unchanged:'the file is byte for byte the one from the good run',
 gone:'there is no output file',
 rewritten:'the file was rewritten: read it and decide whether it says so'
}
export function report(r){
 const lines=[`Broke ${r.input} in a copy, then opened ${r.output}:`,'']
 for(const x of r.results){
  lines.push(`${x.mode.padEnd(8)} exit ${x.timedOut?'none (timed out)':x.exit}  ${SAYS[x.file]}`)
  if(x.file==='rewritten')lines.push(...x.after.trimEnd().split('\n').slice(0,40).map(l=>'  | '+l))
 }
 if(r.originalChanged.length)lines.push('','WARNING: the original folder changed during the run: '+r.originalChanged.slice(0,10).join(', '))
 return lines.join('\n')
}

export function parse(argv){
 const cut=argv.indexOf('--'),head=cut<0?argv:argv.slice(0,cut),o={command:cut<0?[]:argv.slice(cut+1)}
 for(let i=0;i<head.length;i++){
  const k=head[i]
  if(k==='--json')o.json=true
  else if(['--work','--input','--output','--mode'].includes(k)&&head[i+1]!==undefined)o[k.slice(2)]=head[++i]
  else throw Error('Unknown option: '+k)
 }
 if(o.mode)o.modes=o.mode.split(',')
 return o
}

if(process.argv[1]&&import.meta.url===pathToFileURL(realpathSync(process.argv[1])).href){
 try{
  const o=parse(process.argv.slice(2)),r=crash(o)
  console.log(o.json?JSON.stringify(r,null,2):report(r))
  if(r.originalChanged.length)process.exitCode=2
 }catch(e){console.error('Nothing tested.',e.message);process.exitCode=1}
}
