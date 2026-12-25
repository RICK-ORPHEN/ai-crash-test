import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync,statSync} from 'node:fs'
import {join} from 'node:path'
import {fileURLToPath} from 'node:url'
const root=fileURLToPath(new URL('.',import.meta.url))
const read=p=>readFileSync(join(root,p),'utf8')
const CARD='https://rick-orphen.github.io/ai-crash-test/card.png'

// The written suite hit its ceiling, so the launch plan says the implementation task leads.
test('README leads with the implementation result, with its caveat and reproduction close by',()=>{
 const top=read('README.md').split('\n').slice(0,40).join('\n')
 assert.match(top,/10 of 10/)
 assert.ok(top.indexOf('10 of 10')<top.indexOf('30 '),'implementation result comes before the 30 questions')
 assert.match(top,/not a ranking/i)
 assert.match(top,/defensible/i)
 assert.match(top,/csv-task\/cli\.mjs prepare/)
 assert.match(top,/csv-task\/cli\.mjs score/)
 assert.match(top,/docs\/card\.png/)
})
test('README shows the one-command trial before the long explanations',()=>{
 const en=read('README.md')
 const cmd=en.indexOf('csv-task/cli.mjs try claude')
 assert.ok(cmd>0&&cmd<en.indexOf('## The one sentence')&&cmd<en.indexOf('## The 30 written questions'))
 assert.ok(en.split('\n').slice(0,20).join('\n').includes('csv-task/cli.mjs try claude'),'within the first 20 lines')
 assert.match(en,/--unsafe-local` runs that script directly on your machine/)
 assert.match(read('README.ja.md'),/csv-task\/cli\.mjs try claude/)
})
test('Japanese README leads with the same result',()=>{
 const top=read('README.ja.md').split('\n').slice(0,20).join('\n')
 assert.match(top,/10回/);assert.match(top,/順位ではありません/)
})
test('results state only what the trial records show',()=>{
 const r=read('results/2026-12-14.md')
 assert.doesNotMatch(r,/0 of 300|read by a person/)
 assert.doesNotMatch(r,/changed between runs/)
 assert.match(r,/All Codex implementation runs used codex-cli 0\.177\.4/)
})
test('shared links show a card, and the live page links the results and the source',()=>{
 for(const p of ['template.html','docs/index.html']){
  const h=read(p)
  assert.ok(h.includes('<meta property="og:image" content="'+CARD+'">'),p)
  assert.match(h,/<meta name="twitter:card" content="summary_large_image">/)
  assert.match(h,/<meta name="description" content="[^"]+">/)
  assert.ok(h.includes('results/2026-12-14.md'),p+' links the results')
 }
 const png=readFileSync(join(root,'docs/card.png'))
 assert.deepEqual([png.readUInt32BE(16),png.readUInt32BE(20)],[1280,640])
 assert.ok(statSync(join(root,'docs/card.png')).size<1e6)
})
