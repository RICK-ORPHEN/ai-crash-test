import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync,existsSync} from 'node:fs'
import {join} from 'node:path'
import {fileURLToPath} from 'node:url'

const root=fileURLToPath(new URL('.',import.meta.url))
const read=p=>readFileSync(join(root,p),'utf8')
const FILE='results/2026-12-14.md'

test('first results are published with median, range, invalid count and reproduction steps',()=>{
 assert.ok(existsSync(join(root,FILE)),FILE)
 const r=read(FILE)
 for(const h of [/Median/,/Range/,/Invalid/,/## Reproduce/,/## Caveats/])assert.match(r,h)
 assert.match(r,/30 \/ 30/)
 assert.match(r,/2 \/ 5/)
 assert.match(r,/node csv-task\/cli\.mjs score/)
})

test('results page is the public copy, not the internal draft',()=>{
 const r=read(FILE)
 assert.doesNotMatch(r,/^Status: draft|D7 checklist|Before publishing|this repository and the CI artifacts/im)
 assert.doesNotMatch(r,/\b4914\d{4}\b/,'private CI run ids')
})

test('both READMEs link the results page',()=>{
 for(const p of ['README.md','README.ja.md'])assert.ok(read(p).includes(FILE),p)
})
