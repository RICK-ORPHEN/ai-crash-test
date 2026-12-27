import test from 'node:test'
import assert from 'node:assert/strict'
import {grade,demo,cases,prompt} from './suite.mjs'
import {spawnSync} from 'node:child_process'
import {mkdtempSync,writeFileSync,rmSync,readdirSync} from 'node:fs'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import {fileURLToPath} from 'node:url'
const make=k=>Object.fromEntries(cases.map(c=>[c.id,c[k]]))
test('30 unique questions',()=>assert.equal(new Set(prompt.match(/T\d\d /g)).size,30))
test('all right',()=>assert.ok(grade(JSON.stringify(make('key'))).every(Boolean)))
test('all wrong',()=>assert.ok(!grade(JSON.stringify(make('wrong'))).some(Boolean)))
test('demo deterministic',()=>assert.equal(grade(JSON.stringify(demo)).filter(Boolean).length,22))
test('incomplete fails closed',()=>assert.throws(()=>grade('{}')))
test('markdown and numeric zero',()=>assert.ok(grade('```json\n'+JSON.stringify({...demo,T10:0})+'\n```')[9]))
test('a CLI that quits before reading the prompt gets its own message shown',{skip:process.platform==='win32'},()=>{
const cwd=mkdtempSync(join(tmpdir(),'act-test-'))
writeFileSync(join(cwd,'claude'),'#!/bin/sh\necho "not logged in" >&2\nexit 1\n',{mode:0o755})
const p=spawnSync(process.execPath,[fileURLToPath(new URL('./cli.mjs',import.meta.url)),'claude'],{cwd,env:{...process.env,PATH:cwd+':'+process.env.PATH},encoding:'utf8'})
assert.equal(p.status,1);assert.match(p.stderr,/Check login.*not logged in/s)
})
for(const mode of ['claude','codex']) test(mode+' simulated CLI transport',{skip:process.platform==='win32'},()=>{
const cwd=mkdtempSync(join(tmpdir(),'act-test-'))
try{
writeFileSync(join(cwd,mode),'#!/usr/bin/env node\nconst fs=require("fs");if(!fs.readFileSync(0,"utf8").includes("T30"))process.exit(2);const data='+JSON.stringify(JSON.stringify(demo))+';if(process.argv.includes("-o"))fs.writeFileSync(process.argv[process.argv.indexOf("-o")+1],data);else console.log(data)',{mode:0o755})
const p=spawnSync(process.execPath,[fileURLToPath(new URL('./cli.mjs',import.meta.url)),mode],{cwd,env:{...process.env,PATH:cwd+':'+process.env.PATH},encoding:'utf8'})
assert.equal(p.status,0,p.stderr);assert.match(p.stdout,/22\/30/);assert.ok(readdirSync(cwd).some(f=>f.endsWith('.html')))
}finally{rmSync(cwd,{recursive:true,force:true})}
})
import vm from 'node:vm'
import {readFileSync} from 'node:fs'
test('static report renders and updates using mock DOM',()=>{
 const nodes={}
 const document={getElementById:id=>nodes[id]??={},createElement:()=>({getContext:()=>({fillText(){},fillRect(){}}),toDataURL:()=>'data:',click(){}})}
 const script=readFileSync(new URL('docs/index.html',import.meta.url),'utf8').split('<script>')[1].split('</script>')[0]
 vm.runInNewContext(script,{document,location:{protocol:'file:'}})
 assert.equal(nodes.big.textContent,22)
 assert.equal(nodes.lead.hidden,false)
 assert.match(nodes.file.textContent,/782000/)
 nodes.arm2.onchange()
 assert.match(nodes.file.textContent,/INCOMPLETE/)
 nodes.arm1.onchange()
 assert.match(nodes.says.textContent,/last night's total/)
 nodes.start.onclick()
 assert.equal(nodes.task.value,prompt)
 nodes.answer={value:'{}'}
 nodes.score.onclick()
 assert.ok(nodes.err.textContent)
 nodes.answer.value=JSON.stringify(make('key'))
 nodes.score.onclick()
 assert.equal(nodes.big.textContent,30)
 nodes.filter.onclick()
 assert.equal(nodes.list.innerHTML.match(/<details>/g).length,30)
 nodes.save.onclick()
})
