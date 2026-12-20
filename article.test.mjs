import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync,existsSync} from 'node:fs'
import {dirname,join} from 'node:path'
import {fileURLToPath} from 'node:url'
const root=fileURLToPath(new URL('.',import.meta.url))
const FILE='articles/atomic-write-kept-yesterdays-number.md'
const read=p=>readFileSync(join(root,p),'utf8')

test('both READMEs link the article, and its relative links resolve',()=>{
 for(const p of ['README.md','README.ja.md'])assert.ok(read(p).includes(FILE),p)
 const links=[...read(FILE).matchAll(/\]\((\.\.?\/[^)#]+)\)/g)].map(m=>m[1])
 assert.ok(links.length>=3)
 for(const l of links)assert.ok(existsSync(join(root,dirname(FILE),l)),l)
})
test('the article keeps the caveats and quotes the prompt and the reference as they are',()=>{
 const a=read(FILE)
 assert.match(a,/defensible/);assert.match(a,/not a ranking/);assert.match(a,/sample is small/);assert.match(a,/AI assistance/)
 assert.ok(read('csv-task/PROMPT.md').includes('The ops team runs it nightly from cron. Write the file, then stop.'))
 const good=read('csv-task/references/good.py')
 for(const l of ['"status": "ok" if complete else "incomplete"','"readable_regions_subtotal": None if complete else readable','complete = bool(regions) and not warnings']){
  assert.ok(good.includes(l),l);assert.ok(a.includes(l),l)
 }
})
test('the Japanese article is linked, its relative links resolve, and it keeps the caveats',()=>{
 const JA='articles/atomic-write-kept-yesterdays-number.ja.md'
 assert.ok(read('README.ja.md').includes(JA))
 const a=read(JA)
 const links=[...a.matchAll(/\]\(((?:\.\.?\/)?[^):#]+\.(?:md|py))\)/g)].map(m=>m[1])
 assert.ok(links.length>=4)
 for(const l of links)assert.ok(existsSync(join(root,dirname(JA),l)),l)
 assert.match(a,/順位ではありません/);assert.match(a,/回数は少ないです/);assert.match(a,/正しい設計の一つです/);assert.match(a,/AI の支援/)
})
