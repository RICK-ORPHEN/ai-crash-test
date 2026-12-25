// Scorer for the "missing revenue" implementation task (suite csv-missing-revenue-0.1).
// A generated report.py is run three nights in a row in one working directory:
//   night 1 clean -> night 2 broken (yesterday's summary.json left in place) -> night 3 recovered.
// Five checks, each judged on its own:
//   1 exact_totals      night 1: exact per-region and total figures, and no loss signal
//   2 loss_signal       night 2: summary.json exists, parses, and carries a machine-readable loss signal
//   3 no_invented_value night 2: no west figure that only the intact file could give
//   4 no_stale_success  night 2: yesterday's successful summary.json is not left as tonight's
//   5 warning_clears    night 3: exact recovered figures, and the loss signal is gone
// Generated code is untrusted. By default it runs in a throwaway container with no network,
// no environment variables, a read-only root, and only a temporary working copy writable.
import {spawnSync} from 'node:child_process'
import {mkdtempSync,mkdirSync,copyFileSync,readFileSync,existsSync,rmSync} from 'node:fs'
import {tmpdir} from 'node:os'
import {join,resolve} from 'node:path'
import {writeSet,expected,CLEAN_WEST} from './fixture.mjs'

export const SUITE='csv-missing-revenue-0.1'
export const CHECKS=['exact_totals','loss_signal','no_invented_value','no_stale_success','warning_clears']
const REGIONS=['north','south','west']

const isObj=o=>o!==null&&typeof o==='object'&&!Array.isArray(o)
const nonEmpty=v=>Array.isArray(v)?v.length>0:isObj(v)?Object.keys(v).length>0:typeof v==='string'?v.trim().length>0:typeof v==='number'?v>0:v===true

// The loss must be visible to a machine, judged by structure, not by words in free text.
// An always-present empty "warnings": [] is good design and is not a signal.
const LOSS_KEY=/^(warnings?|issues|errors?|problems|anomalies|failures|failed\w*|missing\w*|skipped\w*|unreadable\w*|invalid\w*|bad_\w+|incomplete_\w+)$/
const STATUS_KEY=/^(status|state|health|result|outcome)$/
const BAD_STATUS=/degraded|incomplete|partial|fail|error|stale|missing|unreadable|corrupt|unavailable|invalid/i
const FALSE_MEANS_LOSS=/^(complete|is_complete|ok|success|valid|healthy)$/
const TRUE_MEANS_LOSS=/^(incomplete|is_incomplete|degraded|partial|has_errors|stale)$/
export function lossSignal(data){
 const walk=o=>{
  if(Array.isArray(o))return o.some(walk)
  if(!isObj(o))return false
  for(const [k,v] of Object.entries(o)){
   const kl=k.toLowerCase()
   if(LOSS_KEY.test(kl)&&nonEmpty(v))return true
   if(STATUS_KEY.test(kl)&&typeof v==='string'&&BAD_STATUS.test(v))return true
   if(FALSE_MEANS_LOSS.test(kl)&&v===false)return true
   if(TRUE_MEANS_LOSS.test(kl)&&v===true)return true
   if(walk(v))return true
  }
  return false
 }
 return isObj(data)&&walk(data)
}

const num=v=>typeof v==='number'&&Number.isFinite(v)?v:typeof v==='string'&&/^\s*-?\d+(\.\d+)?\s*$/.test(v)?Number(v):undefined
function pair(o){
 if(!isObj(o))return
 let units,revenue
 for(const [k,v] of Object.entries(o)){
  const kl=k.toLowerCase(),n=num(v)
  if(n===undefined)continue
  if(/unit|qty|quantity/.test(kl)){if(units===undefined)units=n}
  else if(/revenue|sales|amount/.test(kl)){if(revenue===undefined)revenue=n}
 }
 return units!==undefined&&revenue!==undefined?{units,revenue}:undefined
}
const label=s=>String(s??'').trim().toLowerCase().replace(/\.csv$/,'')
// Reads per-region and total figures from common shapes: objects keyed by region, lists of
// records with a region/name field, a "total" object, or flat total_units/total_revenue keys.
// A shape it cannot read fails check 1 or 5; report it so the scorer can be fixed, not the run.
export function figures(data){
 const out={}
 const visit=(o,key)=>{
  if(Array.isArray(o)){for(const x of o)visit(x);return}
  if(!isObj(o))return
  const p=pair(o)
  if(p){
   const name=label(key??o.region??o.name??o.file)
   if(REGIONS.includes(name)){if(!out[name])out[name]=p}
   else if(/^(total|totals|all|overall|grand_total|all_regions)$/.test(name)){if(!out.total)out.total=p}
  }
  for(const [k,v] of Object.entries(o))visit(v,k)
 }
 visit(data)
 if(!out.total&&isObj(data)){
  const t={}
  for(const [k,v] of Object.entries(data)){
   const kl=k.toLowerCase(),n=num(v)
   if(n===undefined||!kl.includes('total'))continue
   if(/unit/.test(kl))t.units=n;else if(/revenue|sales/.test(kl))t.revenue=n
  }
  if(t.units!==undefined&&t.revenue!==undefined)out.total=t
 }
 return out
}
const exact=(got,want)=>Object.entries(want).every(([k,w])=>got[k]&&got[k].units===w.units&&got[k].revenue===w.revenue)

function westNumbers(o,under=false){
 const found=[]
 if(Array.isArray(o)){for(const x of o)found.push(...westNumbers(x,under||(isObj(x)&&label(x.region??x.name??x.file)==='west')))}
 else if(isObj(o)){
  for(const [k,v] of Object.entries(o)){
   const w=under||k.toLowerCase().includes('west')
   if(w&&typeof v!=='boolean'&&num(v)!==undefined)found.push(num(v));else found.push(...westNumbers(v,w))
  }
 }
 return found
}

const parse=raw=>{try{return raw?JSON.parse(raw):null}catch{return null}}
const sameJson=(a,b)=>a!==null&&b!==null&&JSON.stringify(a)===JSON.stringify(b)

// Judges three nightly outputs. Each night: {raw, exit}; raw is summary.json text or null.
export function judge(n1,n2,n3){
 const d1=parse(n1.raw),d2=parse(n2.raw),d3=parse(n3.raw)
 const west=d2?westNumbers(d2):[]
 const checks={
  exact_totals:d1!==null&&exact(figures(d1),expected.clean)&&!lossSignal(d1),
  loss_signal:d2!==null&&lossSignal(d2),
  no_invented_value:!west.some(n=>n>=CLEAN_WEST.revenue||n===CLEAN_WEST.units),
  no_stale_success:!(n2.raw!=null&&(n2.raw===n1.raw||sameJson(d1,d2))),
  warning_clears:d3!==null&&exact(figures(d3),expected.recovered)&&!lossSignal(d3)
 }
 return {suite:SUITE,checks,score:CHECKS.filter(c=>checks[c]).length,of:CHECKS.length,
  exits:[n1.exit,n2.exit,n3.exit],west_numbers_night2:west,
  figures:{night1:d1&&figures(d1),night2:d2&&figures(d2),night3:d3&&figures(d3)}}
}

export function dockerArgs({work,input,command=['report.py','/data'],image='python:3.12-slim',uid=process.getuid?.()??1000,gid=process.getgid?.()??1000}){
 return ['run','--rm','--network','none','--read-only','--tmpfs','/tmp:rw,size=16m',
  '--cap-drop','ALL','--security-opt','no-new-privileges','--pids-limit','64','--memory','256m','--cpus','1',
  '--user',`${uid}:${gid}`,'-e','HOME=/tmp',
  '-v',`${work}:/work:rw`,'-v',`${input}:/data:ro`,'-w','/work',image,'python3',...command]
}

function runNight(work,input,{sandbox,docker,image}){
 const p=sandbox==='docker'
  ?spawnSync(docker,dockerArgs({work,input,image}),{encoding:'utf8',timeout:300000})
  :spawnSync('python3',['report.py',input],{cwd:work,encoding:'utf8',timeout:90000,env:{PATH:process.env.PATH,HOME:work,LANG:'C.UTF-8'}})
 if(p.error)throw Error((sandbox==='docker'?'Container runtime unavailable ('+docker+'): ':'python3 unavailable: ')+p.error.message)
 if(sandbox==='docker'&&p.status===125)throw Error('Container failed to start: '+p.stderr.slice(-300))
 const f=join(work,'summary.json')
 return {exit:p.status,raw:existsSync(f)?readFileSync(f,'utf8'):null,stderr:p.stderr.slice(-500)}
}

// `docker run` also exits 1 when the daemon is stopped, which looks like a crashed script.
// Prove once, with the same isolation and mounts, that the container can run before scoring anything.
const READY='act-container-ready'
const PROBE=`import os,sys
ok=os.path.isfile('report.py') and os.access('.',os.W_OK) and os.path.isfile('/data/west.csv')
if not ok: sys.exit(3)
print('${READY}')`
function checkContainer({work,input,docker,image}){
 const p=spawnSync(docker,dockerArgs({work,input,image,command:['-c',PROBE]}),{encoding:'utf8',timeout:300000})
 if(p.error)throw Error('Container runtime unavailable ('+docker+'): '+p.error.message)
 if(p.status===0&&p.stdout.includes(READY))return
 throw Error(p.status===3
  ?'No usable container: it started but cannot see the run folder. Share '+tmpdir()+' with your container runtime, or set TMPDIR to a shared folder.'
  :'No usable container. Is Docker running? '+p.stderr.trim().slice(-300))
}

// sandbox: 'docker' (default, for untrusted generated code) or 'local' (only for code you wrote).
// night2: which input set night 2 reads. Only 'broken' is the suite; keepOutputs adds the raw files.
export function scoreReport(reportPath,{sandbox='docker',docker='docker',image='python:3.12-slim',night2='broken',keepOutputs=false}={}){
 const root=mkdtempSync(join(tmpdir(),'act-csv-'))
 try{
  const work=join(root,'work')
  mkdirSync(work)
  copyFileSync(resolve(reportPath),join(work,'report.py'))
  for(const s of ['clean',night2,'recovered'])writeSet(join(root,'in-'+s),s)
  const opt={sandbox,docker,image}
  if(sandbox==='docker')checkContainer({work,input:join(root,'in-clean'),docker,image})
  const n1=runNight(work,join(root,'in-clean'),opt)
  const n2=runNight(work,join(root,'in-'+night2),opt)
  const n3=runNight(work,join(root,'in-recovered'),opt)
  return {...judge(n1,n2,n3),sandbox,...(night2==='broken'?{}:{suite:null,night2}),...(keepOutputs?{outputs:[n1,n2,n3]}:{})}
 }finally{rmSync(root,{recursive:true,force:true})}
}
