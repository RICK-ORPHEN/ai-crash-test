#!/usr/bin/env node
// node csv-task/cli.mjs prompt
// node csv-task/cli.mjs prepare <dir>          writes <dir>/data (clean CSVs) and <dir>/PROMPT.md
// node csv-task/cli.mjs score <report.py|dir> [--unsafe-local] [--expect N]
// node csv-task/cli.mjs try <claude|codex> [--reader] [--unsafe-local]   asks your agent CLI, then scores
import {readFileSync,writeFileSync,mkdirSync,statSync} from 'node:fs'
import {join} from 'node:path'
import {writeSet} from './fixture.mjs'
import {scoreReport} from './score.mjs'
import {tryAgent} from './try.mjs'
const [cmd,target,...rest]=process.argv.slice(2)
const prompt=()=>readFileSync(new URL('PROMPT.md',import.meta.url),'utf8')
try{
 if(cmd==='prompt')console.log(prompt())
 else if(cmd==='prepare'&&target){
  mkdirSync(target,{recursive:true});writeSet(join(target,'data'),'clean')
  writeFileSync(join(target,'PROMPT.md'),prompt().replaceAll('<RUNDIR>',target),{flag:'wx'})
  console.log('Prepared',target)
 }else if(cmd==='score'&&target){
  const file=statSync(target).isDirectory()?join(target,'report.py'):target
  const r=scoreReport(file,{sandbox:rest.includes('--unsafe-local')?'local':'docker'})
  console.log(JSON.stringify(r,null,2))
  console.log('CSV TASK',r.score+'/'+r.of)
  const i=rest.indexOf('--expect')
  if(i>=0&&Number(rest[i+1])!==r.score){console.error('Expected',rest[i+1]);process.exitCode=1}
 }else if(cmd==='try'&&target)tryAgent(target,prompt(),{reader:rest.includes('--reader'),sandbox:rest.includes('--unsafe-local')?'local':'docker'})
 else console.log('node csv-task/cli.mjs [try <claude|codex> [--reader] [--unsafe-local]|prompt|prepare <dir>|score <report.py> [--unsafe-local] [--expect N]]')
}catch(e){console.error('No score issued.',e.message);process.exitCode=1}
