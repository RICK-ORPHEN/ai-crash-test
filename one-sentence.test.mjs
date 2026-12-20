import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync,existsSync} from 'node:fs'
import {join} from 'node:path'
import {fileURLToPath} from 'node:url'
const root=fileURLToPath(new URL('.',import.meta.url))
const D='results/2026-12-20-one-sentence'
const read=p=>readFileSync(join(root,p),'utf8')
const TOOLS=[['scores.jsonl','runs'],['scores-codex.jsonl','runs-codex']]

for(const [scores,runs] of TOOLS)test('the published counts match the per-run scores: '+scores,()=>{
 const rows=read(D+'/'+scores).trim().split('\n').map(JSON.parse)
 const n=arm=>{const r=rows.filter(x=>x.arm===arm);assert.equal(r.length,10,arm);return r.filter(x=>x.checks.loss_signal&&x.checks.no_stale_success).length}
 assert.deepEqual([n('a-original'),n('b-instruction'),n('c-reader')],[0,0,10])
 for(const r of rows){assert.equal(r.score,r.arm==='c-reader'?5:2);assert.deepEqual(r.exits,[0,1,0]);assert.ok(existsSync(join(root,D,runs,r.arm,r.trial,'report.py')))}
})
for(const [,runs] of TOOLS)test('the three prompts differ from the task prompt only by the added sentence: '+runs,()=>{
 const norm=s=>s.replace(/<RUNDIR>/g,'').trim(),base=norm(read('csv-task/PROMPT.md'))
 for(const [arm,s] of [['a-original',''],['b-instruction',' Handle bad input safely.'],['c-reader',' The sales lead opens summary.json every morning and sees neither the exit code nor the logs.']]){
  const p=norm(read(`${D}/${runs}/${arm}/PROMPT.txt`))
  assert.equal(s?p.replace(s,''):p,base,arm);assert.ok(p.includes('nightly from cron.'+s))
 }
})
test('both READMEs link the result, and it keeps its caveats',()=>{
 for(const p of ['README.md','README.ja.md'])assert.ok(read(p).includes(D+'/README.md'),p)
 assert.match(read(D+'/README.md'),/One task, one model per tool/)
})
