// One command: give the task to your agent CLI, run its script for three nights, print what the file said.
//   node csv-task/cli.mjs try claude|codex [--reader] [--unsafe-local]
import {spawnSync} from 'node:child_process'
import {mkdtempSync,writeFileSync,existsSync,realpathSync} from 'node:fs'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import {writeSet} from './fixture.mjs'
import {scoreReport} from './score.mjs'

const CRON='The ops team runs it nightly from cron.'
export const READER='The sales lead opens summary.json every morning and sees neither the exit code nor the logs.'
export function taskPrompt(template,dir,{reader=false}={}){
 if(!template.includes(CRON))throw Error('PROMPT.md no longer contains the cron sentence.')
 return (reader?template.replace(CRON,()=>CRON+' '+READER):template).replaceAll('<RUNDIR>',()=>dir)
}

// The agent can write files in the run folder. Your own settings and instructions apply.
export const AGENTS={
 claude:()=>['-p','--permission-mode','acceptEdits','--tools','Read,Write,Edit,Glob,Grep'],
 codex:dir=>['exec','--skip-git-repo-check','--sandbox','workspace-write','-C',dir,'-']
}

const money=n=>n===undefined?'no total':n.toLocaleString('en-US')
const total=(r,n)=>money(r.figures[n]?.total?.revenue)
const row=([n,t,e,s])=>`${n} ${t.padStart(9)}  exit ${e}  ${s}`
const morning=r=>!r.checks.no_stale_success?"last night's file, no warning"
  :r.checks.loss_signal?"tonight's file, says something is missing"
  :r.figures.night2===null?'no readable summary.json'
  :"tonight's file, does not say anything is missing"
// The same script on a night when west.csv never arrives. Shown next to the score, not part of it.
export const missingNight=r=>row(['Extra    west.csv missing',total(r,'night2'),r.exits[1],morning(r)])

export function nights(r){
 return [
  ['Night 1  clean input     ',total(r,'night1'),r.exits[0],r.checks.exact_totals?'correct':'not the expected figures'],
  ['Night 2  west.csv broken ',total(r,'night2'),r.exits[1],morning(r)],
  ['Night 3  repaired        ',total(r,'night3'),r.exits[2],r.checks.warning_clears?'correct':'not the expected figures, or the warning stayed']
 ].map(row).join('\n')
}

export function tryAgent(agent,template,{reader=false,sandbox='docker',docker='docker',log=console.log}={}){
 if(!Object.hasOwn(AGENTS,agent))throw Error('Choose claude or codex. For any other agent use prepare and score.')
 // Check before the agent spends anything.
 if(sandbox==='docker'){
  const d=spawnSync(docker,['version'],{encoding:'utf8',timeout:30000})
  if(d.error||d.status!==0)throw Error("Docker is not running, and the agent's script is run in a container. Start Docker, or add --unsafe-local to run that script directly on this machine.")
 }
 const dir=realpathSync(mkdtempSync(join(tmpdir(),'act-try-')))
 writeSet(join(dir,'data'),'clean')
 const input=taskPrompt(template,dir,{reader})
 writeFileSync(join(dir,'PROMPT.md'),input)
 log(`Asking ${agent} to write ${join(dir,'report.py')} ...`)
 const p=spawnSync(agent,AGENTS[agent](dir),{cwd:dir,input,encoding:'utf8',timeout:600000})
 // An agent that quits at once (for example, not logged in) can break the pipe. Its own message is the useful one.
 const unread=p.error?.code==='EPIPE'
 if(p.error&&!unread)throw Error(agent+' could not run: '+p.error.message)
 if(p.status!==0)throw Error(agent+' failed. Check login and CLI version. '+(p.stderr||p.stdout||'').trim().slice(-300))
 const file=join(dir,'report.py')
 if(!existsSync(file))throw Error(agent+' left no report.py in '+dir)
 if(unread)throw Error(agent+' stopped before reading the whole prompt, so its script is not scored.')
 const r=scoreReport(file,{sandbox,docker})
 log('\n'+nights(r)+'\n\nCSV TASK '+r.score+'/'+r.of+'  '+file)
 const missing=scoreReport(file,{sandbox,docker,night2:'missing'})
 log('\nNot scored: the same script when the file is gone instead of broken.\n'+missingNight(missing))
 return {...r,file,missing}
}
