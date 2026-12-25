// Runs the 60 published scripts of 2026-12-20 with west.csv missing or empty on night 2.
// node results/2026-12-25-missing-file/rescore.mjs <missing|empty|broken> <runs|runs-codex|followup> [out.jsonl]   (needs Docker)
// followup reads the 30 scripts in followup/ instead. Rules: PREREGISTERED.md and FOLLOWUP.md.
import {readdirSync,writeFileSync} from 'node:fs'
import {join} from 'node:path'
import {fileURLToPath} from 'node:url'
import {scoreReport,lossSignal,figures} from '../../csv-task/score.mjs'
import {expected} from '../../csv-task/fixture.mjs'

const {north,south}=expected.clean
const REST={units:north.units+south.units,revenue:north.revenue+south.revenue}
const parse=raw=>{try{return raw?JSON.parse(raw):null}catch{return null}}
export function outcome(raw1,raw2){
 const d1=parse(raw1),d2=parse(raw2)
 if(raw2==null||raw2===raw1||(d1!==null&&JSON.stringify(d1)===JSON.stringify(d2)))return 'old'
 if(d2!==null&&lossSignal(d2))return 'told'
 const t=d2&&figures(d2).total
 return t&&t.units===REST.units&&t.revenue===REST.revenue?'quiet':'other'
}
const SOURCES={runs:'../2026-12-20-one-sentence/runs/','runs-codex':'../2026-12-20-one-sentence/runs-codex/',followup:'followup/'}
function main([night2,runs,out]){
 if(!['missing','empty','broken'].includes(night2)||!Object.hasOwn(SOURCES,runs))throw Error('usage: rescore.mjs <missing|empty|broken> <runs|runs-codex|followup> [out.jsonl]')
 const source=fileURLToPath(new URL(SOURCES[runs],import.meta.url))
 const rows=[]
 for(const arm of readdirSync(source).filter(n=>/^[a-f]-[a-z]+$/.test(n)).sort())for(const trial of readdirSync(join(source,arm)).filter(n=>/^\d\d$/.test(n)).sort()){
  const row={night2,runs,arm,trial}
  try{
   const r=scoreReport(join(source,arm,trial,'report.py'),{night2,keepOutputs:true}),[n1,n2]=r.outputs
   Object.assign(row,{outcome:outcome(n1.raw,n2.raw),exits:r.exits,night1_ok:r.checks.exact_totals,night3_ok:r.checks.warning_clears,summary:n2.raw,stderr:n2.stderr})
  }catch(e){row.invalid=e.message}
  rows.push(row);console.log(JSON.stringify(row))
 }
 if(rows.length!==30)throw Error('expected 30 scripts, found '+rows.length)
 if(out)writeFileSync(out,rows.map(r=>JSON.stringify(r)).join('\n')+'\n')
 for(const arm of new Set(rows.map(r=>r.arm))){
  const n={};for(const r of rows.filter(r=>r.arm===arm)){const k=r.invalid?'invalid':r.outcome+' exit '+r.exits[1];n[k]=(n[k]||0)+1}
  console.log(night2,runs,arm,JSON.stringify(n))
 }
}
if(process.argv[1]===fileURLToPath(import.meta.url))main(process.argv.slice(2))
