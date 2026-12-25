import test from 'node:test'
import assert from 'node:assert/strict'
import {spawnSync} from 'node:child_process'
import {fileURLToPath} from 'node:url'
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
