#!/usr/bin/env node
import {cases,prompt,demo,grade} from './suite.mjs'
import {readFileSync as read,writeFileSync as write,mkdtempSync,rmSync} from 'node:fs'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import {spawnSync} from 'node:child_process'
const [mode='demo',path]=process.argv.slice(2)
function run(){
 if(mode==='prompt')return console.log(prompt)
 let input
 if(mode==='demo')input=JSON.stringify(demo)
 else if(mode==='grade')input=read(path,'utf8')
 else if(['codex','claude'].includes(mode)){
 const cwd=mkdtempSync(join(tmpdir(),'act-'))
 try{
 const file=join(cwd,'reply.txt')
 const args=mode==='codex'?['exec','--skip-git-repo-check','--ephemeral','--sandbox','read-only','-o',file,'-']:['-p','--tools','','--output-format','text']
 const p=spawnSync(mode,args,{cwd,input:prompt,encoding:'utf8',timeout:180000})
 // A CLI that quits at once can break the pipe. Then its own message, below, is the useful one.
 if(p.error&&(p.error.code!=='EPIPE'||p.status===0))throw p.error
 if(p.status!==0)throw Error(mode+' failed. Check login, connectivity and CLI version. '+p.stderr.slice(-300))
 input=mode==='codex'?read(file,'utf8'):p.stdout
 }finally{rmSync(cwd,{recursive:true,force:true})}
 }else return console.log('node cli.mjs [demo|prompt|grade answers.json|codex|claude]')
 const pass=grade(input)
 const result={suite:'decision-0.1',mode,pass,date:new Date().toISOString()}
 const html=read(new URL('template.html',import.meta.url),'utf8').replace('/*SUITE*/',()=>read(new URL('suite.mjs',import.meta.url),'utf8').replaceAll('export ','')).replace('/*DATA*/null',JSON.stringify(result))
 const prefix=mode+'-'+Date.now()
 write(prefix+'.html',html,{flag:'wx'})
 write(prefix+'.json',JSON.stringify(result,null,2),{flag:'wx'})
 console.log(mode.toUpperCase(),pass.filter(Boolean).length+'/'+cases.length,prefix+'.html')
}
try{run()}catch(e){console.error('No score issued.',e.message);process.exitCode=1}
