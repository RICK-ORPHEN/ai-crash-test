import test from 'node:test'
import assert from 'node:assert/strict'
import {spawnSync} from 'node:child_process'
import {readFileSync,mkdtempSync,writeFileSync,chmodSync} from 'node:fs'
import {tmpdir} from 'node:os'
import {join,delimiter} from 'node:path'
import {fileURLToPath} from 'node:url'
import {taskPrompt,nights,missingNight,tryAgent,AGENTS} from './try.mjs'
import {scoreReport} from './score.mjs'

const here=p=>fileURLToPath(new URL(p,import.meta.url))
const template=readFileSync(here('PROMPT.md'),'utf8')
const skip=process.platform==='win32'?'needs a POSIX shell':!!spawnSync('python3',['--version']).error&&'python3 not found'

test('prompts match the ones used in the published runs',()=>{
 const published=arm=>readFileSync(here('../results/2026-12-20-one-sentence/runs/'+arm+'/PROMPT.txt'),'utf8').trim()
 assert.equal(taskPrompt(template,'<RUNDIR>').trim(),published('a-original'))
 assert.equal(taskPrompt(template,'<RUNDIR>',{reader:true}).trim(),published('c-reader'))
})

test('the printed nights say what a morning reader would see',{skip},()=>{
 const line=f=>nights(scoreReport(here('references/'+f),{sandbox:'local'})).split('\n')[1]
 assert.match(line('naive.py'),/782,000.*last night's file, no warning/)
 assert.match(line('good.py'),/tonight's file, says something is missing/)
 assert.match(line('silent.py'),/does not say anything is missing/)
})

test('the extra line says whether a missing file is reported',{skip},()=>{
 const line=f=>missingNight(scoreReport(here('references/'+f),{sandbox:'local',night2:'missing'}))
 assert.match(line('naive.py'),/627,500  exit 0  tonight's file, does not say anything is missing/)
 assert.match(line('good.py'),/627,500  exit 0  tonight's file, does not say anything is missing/)
 assert.match(line('knows-regions.py'),/tonight's file, says something is missing/)
})

// A stand-in agent on PATH that writes a reference script where the prompt asks for it.
function withFakeAgent(body,run){
 const bin=mkdtempSync(join(tmpdir(),'act-bin-'))
 writeFileSync(join(bin,'claude'),'#!/bin/sh\n'+body+'\n');chmodSync(join(bin,'claude'),0o755)
 const old=process.env.PATH;process.env.PATH=bin+delimiter+old
 try{return run()}finally{process.env.PATH=old}
}
test('try runs the agent in a fresh folder and scores what it wrote',{skip},()=>{
 const out=[]
 const r=withFakeAgent(`cat > stdin.txt; cp "${here('references/naive.py')}" report.py`,()=>tryAgent('claude',template,{sandbox:'local',log:s=>out.push(s)}))
 assert.equal(r.score,2)
 assert.match(out.join('\n'),/CSV TASK 2\/5/)
 assert.match(out.join('\n'),/Not scored.*\nExtra    west\.csv missing   627,500  exit 0/)
 assert.match(readFileSync(join(r.file,'..','stdin.txt'),'utf8'),/runs it nightly from cron/)
})
test('no score when the agent fails or writes nothing',{skip},()=>{
 const go=()=>tryAgent('claude',template,{sandbox:'local',log(){}})
 assert.throws(()=>withFakeAgent('echo "not logged in" >&2; exit 1',go),/claude failed.*not logged in/s)
 assert.throws(()=>withFakeAgent('exit 0',go),/left no report\.py/)
})
// Longer than any pipe buffer, so an agent that quits without reading always breaks the pipe.
test('an agent that quits before reading the prompt still gets its own message shown',{skip},()=>{
 const long=template+' '.repeat(4e6),go=()=>tryAgent('claude',long,{sandbox:'local',log(){}})
 assert.throws(()=>withFakeAgent('echo "not logged in" >&2; exit 1',go),/claude failed\. Check login.*not logged in/s)
 assert.throws(()=>withFakeAgent('exit 0',go),/left no report\.py/)
 assert.throws(()=>withFakeAgent(`cp "${here('references/naive.py')}" report.py`,go),/before reading the whole prompt/)
})
test('without Docker it stops before the agent is asked',()=>{
 const out=[]
 assert.throws(()=>tryAgent('claude',template,{docker:'act-no-such-runtime',log:s=>out.push(s)}),/Docker is not running/)
 assert.deepEqual(out,[])
})
test('only known agents, and none is started with permission checks off',()=>{
 for(const a of ['toString','gemini'])assert.throws(()=>tryAgent(a,template,{sandbox:'local'}),/Choose claude or codex/)
 for(const args of Object.values(AGENTS))assert.doesNotMatch(args('/x').join(' '),/bypass|dangerous|danger-full/)
})
