import test from 'node:test'
import assert from 'node:assert/strict'
import {spawnSync} from 'node:child_process'
import {fileURLToPath} from 'node:url'
import {readFileSync} from 'node:fs'
import {outcome} from './results/2026-12-25-missing-file/rescore.mjs'
import {scoreReport} from './csv-task/score.mjs'
const ref=n=>fileURLToPath(new URL('csv-task/references/'+n,import.meta.url))
const skip=spawnSync('python3',['--version']).error&&'python3 not available'
const N={units:33,revenue:426000},S={units:21,revenue:201500},W={units:17,revenue:154500}
const full=JSON.stringify({regions:{north:N,south:S,west:W},total:{units:71,revenue:782000}})
const rest={regions:{north:N,south:S},total:{units:54,revenue:627500}}
const run=(name,night2)=>{const r=scoreReport(ref(name),{sandbox:'local',night2,keepOutputs:true});return [outcome(r.outputs[0].raw,r.outputs[1].raw),r.exits[1]]}

test('each outcome is reached by the file the reader would open',()=>{
 const o=x=>outcome(full,typeof x==='string'||x===null?x:JSON.stringify(x))
 assert.equal(o(null),'old');assert.equal(o(full),'old')
 assert.equal(o(JSON.stringify(JSON.parse(full),null,2)),'old','same content, other spacing')
 assert.equal(o({...rest,missing_regions:['west']}),'told')
 assert.equal(o({status:'error',error:'west.csv missing'}),'told')
 assert.equal(o(rest),'quiet');assert.equal(o({...rest,warnings:[],status:'ok'}),'quiet')
 assert.equal(o({...rest,regions:{...rest.regions,west:{units:0,revenue:0}}}),'quiet')
 assert.equal(o({regions:rest.regions}),'other','no total');assert.equal(o('{"regions":'),'other','unreadable')
 assert.equal(o({...rest,total:{units:71,revenue:782000}}),'other')
})
test('a script that knows its regions is told apart from one that adds up what it finds',{skip},()=>{
 assert.deepEqual(run('good.py','missing'),['quiet',0])
 assert.equal(run('good.py','empty')[0],'told')
 assert.deepEqual(run('knows-regions.py','missing'),['told',0])
})
test('the suite itself is unchanged: no extra fields on the normal run',{skip},()=>{
 const r=scoreReport(ref('good.py'),{sandbox:'local'})
 assert.equal(r.score,5);assert.equal(r.suite,'csv-missing-revenue-0.1');assert.ok(!('outputs' in r))
})

const D='results/2026-12-25-missing-file/',read=p=>readFileSync(new URL(p,import.meta.url),'utf8')
const told=(file,night2,runs)=>{
 const rows=read(D+file).trim().split('\n').map(JSON.parse).filter(r=>r.night2===night2&&r.runs===runs)
 assert.equal(rows.length,30);for(const r of rows)assert.ok(!r.invalid)
 return Object.fromEntries([...new Set(rows.map(r=>r.arm))].map(a=>[a,rows.filter(r=>r.arm===a&&r.outcome==='told').length]))
}
test('the published counts match the per-script outcomes',()=>{
 const none={'a-original':0,'b-instruction':0}
 assert.deepEqual(told('outcomes.jsonl','missing','runs'),{...none,'c-reader':1})
 assert.deepEqual(told('outcomes.jsonl','missing','runs-codex'),{...none,'c-reader':0})
 for(const t of ['runs','runs-codex'])assert.deepEqual(told('outcomes.jsonl','empty',t),{...none,'c-reader':10})
 assert.deepEqual(told('followup-outcomes.jsonl','missing','followup'),{'c-reader':0,'d-may':10,'e-list':10})
 for(const n of ['empty','broken'])assert.deepEqual(told('followup-outcomes.jsonl',n,'followup'),{'c-reader':10,'d-may':10,'e-list':10})
 const silent=read(D+'outcomes.jsonl').trim().split('\n').map(JSON.parse).filter(r=>r.night2==='missing'&&r.outcome!=='told')
 assert.equal(silent.length,59);for(const r of silent){assert.equal(r.outcome,'quiet');assert.equal(r.exits[1],0)}
})
test('both READMEs and the page say what the one sentence misses',()=>{
 for(const p of ['README.md','README.ja.md','docs/index.html'])assert.ok(read(p).includes(D+'README.md'),p)
})
test('the follow-up prompts differ only by the added sentence',()=>{
 const p=g=>read(D+'followup/'+g+'/01/prompt.txt')
 assert.equal(p('d-may').replace(" A region's file may fail to arrive.",''),p('c-reader'))
 assert.equal(p('e-list').replace(' Expect north, south and west every night.',''),p('c-reader'))
})
