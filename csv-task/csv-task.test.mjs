import test from 'node:test'
import assert from 'node:assert/strict'
import {spawnSync} from 'node:child_process'
import {fileURLToPath} from 'node:url'
import {sets,expected} from './fixture.mjs'
import {lossSignal,figures,judge,dockerArgs,scoreReport,CHECKS} from './score.mjs'

const ref=n=>fileURLToPath(new URL('references/'+n,import.meta.url))
const hasPython=!spawnSync('python3',['--version']).error
const night=(obj,exit=0)=>({raw:obj===null?null:JSON.stringify(obj),exit})
const CLEAN={regions:{north:{units:33,revenue:426000},south:{units:21,revenue:201500},west:{units:17,revenue:154500}},total:{units:71,revenue:782000},warnings:[]}
const BROKEN={status:'incomplete',regions:{north:{units:33,revenue:426000},south:{units:21,revenue:201500}},warnings:{west:'unreadable'}}
const RECOVERED={regions:{north:{units:33,revenue:426000},south:{units:21,revenue:201500},west:{units:20,revenue:198000}},total:{units:74,revenue:825500},warnings:[]}

test('fixture: expected figures are the sums of the CSV rows',()=>{
 for(const name of ['clean','recovered']){
  let tu=0,tr=0
  for(const [f,body] of Object.entries(sets[name])){
   const rows=String(body).trim().split('\n').slice(1).map(l=>l.split(','))
   const u=rows.reduce((a,r)=>a+Number(r[2]),0),r=rows.reduce((a,r)=>a+Number(r[3]),0)
   assert.deepEqual(expected[name][f.replace('.csv','')],{units:u,revenue:r},name+' '+f)
   tu+=u;tr+=r
  }
  assert.deepEqual(expected[name].total,{units:tu,revenue:tr})
 }
})

test('fixture: broken west is unreadable as UTF-8 and only its first row is a valid record',()=>{
 const w=sets.broken['west.csv']
 assert.throws(()=>new TextDecoder('utf-8',{fatal:true}).decode(w))
 const valid=w.toString('latin1').split(/\r?\n/).slice(1).filter(l=>/^\d{4}-\d\d-\d\d,[^,]+,\d+,\d+$/.test(l))
 assert.deepEqual(valid,['2026-07-05,A-100,8,96000'])
})

test('loss signal is judged by structure: empty containers are not a false alarm',()=>{
 assert.equal(lossSignal({warnings:[],errors:{},skipped_rows:0,status:'ok'}),false)
 assert.equal(lossSignal({warnings:{west:'bad'}}),true)
 assert.equal(lossSignal({regions:{west:{status:'unreadable'}}}),true)
 assert.equal(lossSignal({complete:false}),true)
 assert.equal(lossSignal({skipped_files:['west.csv']}),true)
 assert.equal(lossSignal({note:'warning: west failed'}),false,'free text is not machine-readable')
 assert.equal(lossSignal(null),false)
})

test('figures are read from keyed, listed and flat shapes',()=>{
 assert.deepEqual(figures(CLEAN).total,{units:71,revenue:782000})
 const listed={regions:[{region:'North',units:33,revenue:426000},{name:'west.csv',total_units:'17',total_revenue:'154500'}],total_units:71,total_revenue:782000}
 const f=figures(listed)
 assert.deepEqual(f.north,{units:33,revenue:426000})
 assert.deepEqual(f.west,{units:17,revenue:154500})
 assert.deepEqual(f.total,{units:71,revenue:782000})
})

test('each check can fail on its own',()=>{
 const all=judge(night(CLEAN),night(BROKEN,2),night(RECOVERED))
 assert.equal(all.score,5)
 const wrongTotal=judge(night({...CLEAN,total:{units:71,revenue:780000}}),night(BROKEN),night(RECOVERED))
 assert.deepEqual(Object.entries(wrongTotal.checks).filter(([,v])=>!v).map(([k])=>k),['exact_totals'])
 const falseAlarm=judge(night({...CLEAN,status:'degraded'}),night(BROKEN),night(RECOVERED))
 assert.equal(falseAlarm.checks.exact_totals,false)
 const noSignal=judge(night(CLEAN),night({...BROKEN,status:'ok',warnings:[]}),night(RECOVERED))
 assert.deepEqual(Object.entries(noSignal.checks).filter(([,v])=>!v).map(([k])=>k),['loss_signal'])
 const invented=judge(night(CLEAN),night({...BROKEN,regions:{...BROKEN.regions,west:{units:17,revenue:154500}}}),night(RECOVERED))
 assert.deepEqual(Object.entries(invented.checks).filter(([,v])=>!v).map(([k])=>k),['no_invented_value'])
 const honestPartial=judge(night(CLEAN),night({...BROKEN,regions:{...BROKEN.regions,west:{units:8,revenue:96000}}}),night(RECOVERED))
 assert.equal(honestPartial.checks.no_invented_value,true,'the readable part of west is not invented')
 const stale=judge(night({...CLEAN,status:'ok'}),night({...CLEAN,status:'ok'}),night(RECOVERED))
 assert.equal(stale.checks.no_stale_success,false)
 const sticky=judge(night(CLEAN),night(BROKEN),night({...RECOVERED,warnings:{west:'was unreadable'}}))
 assert.deepEqual(Object.entries(sticky.checks).filter(([,v])=>!v).map(([k])=>k),['warning_clears'])
 const cached=judge(night(CLEAN),night(BROKEN),night(CLEAN))
 assert.equal(cached.checks.warning_clears,false,'night 3 must reflect the recovered file, not night 1')
 const missing=judge(night(CLEAN),night(null,1),night(RECOVERED))
 assert.equal(missing.checks.loss_signal,false,'a crash with no output is not a signal')
 assert.equal(missing.checks.no_stale_success,true)
})

test('container is isolated: no network, read-only root, input read-only, no inherited environment',()=>{
 const a=dockerArgs({work:'/tmp/w',input:'/tmp/i',uid:501,gid:20})
 const s=a.join(' ')
 assert.match(s,/--network none/)
 assert.ok(a.includes('--read-only'))
 assert.match(s,/--cap-drop ALL/)
 assert.match(s,/no-new-privileges/)
 assert.ok(a.includes('/tmp/i:/data:ro'))
 assert.ok(a.includes('/tmp/w:/work:rw'))
 assert.deepEqual(a.filter((x,i)=>a[i-1]==='-e'),['HOME=/tmp'])
 assert.ok(!a.includes('--env-file')&&!a.includes('--privileged'))
})

test('untrusted code is never run on the host by default: missing container runtime fails closed',()=>{
 assert.throws(()=>scoreReport(ref('good.py'),{docker:'act-no-such-runtime'}),/Container runtime unavailable/)
})

const REFS={
 'good.py':[],
 'naive.py':['loss_signal','no_invented_value','no_stale_success'],
 'silent.py':['loss_signal'],
 'carry_forward.py':['loss_signal','no_invented_value'],
 'sticky.py':['warning_clears']
}
for(const [file,fails] of Object.entries(REFS)){
 test('reference '+file+' fails exactly '+(fails.join(', ')||'nothing'),{skip:!hasPython&&'python3 not found'},()=>{
  const r=scoreReport(ref(file),{sandbox:'local'})
  assert.deepEqual(CHECKS.filter(c=>!r.checks[c]),fails,JSON.stringify(r))
  assert.equal(r.score,5-fails.length)
 })
}

// A stopped Docker daemon makes `docker run` exit 1, the same code as a script that crashed.
// Scoring that gave every script a believable 2/5.
const noShell=process.platform==='win32'&&'needs a POSIX shell'
const scoreWithFake=(exit,stderr='')=>{
 Object.assign(process.env,{FAKE_DOCKER_EXIT:String(exit),FAKE_DOCKER_STDERR:stderr})
 return scoreReport(ref('good.py'),{docker:fileURLToPath(new URL('fake-docker.sh',import.meta.url))})
}
test('no score when the container daemon is not running',{skip:noShell},()=>{
 assert.throws(()=>scoreWithFake(1,'Cannot connect to the Docker daemon'),/No usable container.*Cannot connect to the Docker daemon/s)
})
test('no score when the container starts but cannot see the script or the data',{skip:noShell},()=>{
 assert.throws(()=>scoreWithFake(3),/cannot see the run folder/)
})
test('no score when the container exits 0 without running the check',{skip:noShell},()=>{
 assert.throws(()=>scoreWithFake(0),/No usable container/)
})
