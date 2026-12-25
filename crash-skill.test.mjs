import test from 'node:test'
import assert from 'node:assert/strict'
import {spawnSync} from 'node:child_process'
import {copyFileSync,mkdirSync,mkdtempSync,readFileSync,readdirSync,realpathSync,symlinkSync,writeFileSync} from 'node:fs'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import {fileURLToPath} from 'node:url'
import {writeSet} from './csv-task/fixture.mjs'
import {crash,parse,report} from './tools/crash.mjs'

const here=p=>fileURLToPath(new URL(p,import.meta.url))
const skip=process.platform==='win32'?'needs python3 and POSIX links':!!spawnSync('python3',['--version']).error&&'python3 not found'
function job(ref){
 const work=mkdtempSync(join(tmpdir(),'act-job-'))
 writeSet(join(work,'data'),'clean')
 if(ref)copyFileSync(here('./csv-task/references/'+ref),join(work,'report.py'))
 return work
}
const go=(work,extra={})=>crash({work,input:'data/west.csv',output:'summary.json',command:['python3','report.py','data'],...extra})
const files=r=>Object.fromEntries(r.results.map(x=>[x.mode,x.file]))

test('a job that keeps the old file is reported as unchanged, one that writes a status as rewritten',{skip},()=>{
 const stale=go(job('naive.py'),{modes:['garbled']})
 assert.deepEqual(files(stale),{garbled:'unchanged'})
 assert.notEqual(stale.results[0].exit,0)
 assert.match(report(stale),/byte for byte the one from the good run/)
 const told=go(job('good.py'),{modes:['garbled']})
 assert.deepEqual(files(told),{garbled:'rewritten'})
 assert.match(report(told),/incomplete/)
})
test('a silent partial total is shown to the judge, not passed',{skip},()=>{
 const r=go(job('silent.py'),{modes:['garbled']})
 assert.equal(r.results[0].file,'rewritten')
 assert.equal(r.results[0].exit,0)
 assert.match(report(r),/read it and decide/)
})
test('the original folder is not touched, and nothing is left in it',{skip},()=>{
 const work=job('good.py'),before=readFileSync(join(work,'data/west.csv'))
 const r=go(work)
 assert.deepEqual(r.results.map(x=>x.mode),['garbled','empty','missing'])
 assert.deepEqual(r.originalChanged,[])
 assert.ok(readFileSync(join(work,'data/west.csv')).equals(before))
 assert.deepEqual(readdirSync(work).sort(),['data','report.py'])
})
test('a job that writes outside the copy is caught',{skip},()=>{
 const work=job()
 writeFileSync(join(work,'report.py'),`open(${JSON.stringify(join(work,'leak.txt'))},'w').write('x')\nopen('summary.json','w').write('1')\n`)
 const r=go(work,{modes:['empty']})
 assert.deepEqual(r.originalChanged,['leak.txt'])
 assert.match(report(r),/WARNING: the original folder changed/)
})
test('it refuses what could reach the original files',{skip},()=>{
 const work=job('good.py')
 assert.throws(()=>go(work,{command:['python3',join(work,'report.py'),'data']}),/names the original folder/)
 assert.throws(()=>go(work,{input:'../x'}),/inside --work/)
 assert.throws(()=>go(work,{input:'/etc/hosts'}),/inside --work/)
 assert.throws(()=>go(work,{output:'data/west.csv'}),/same file/)
 symlinkSync(join(realpathSync(work),'data/north.csv'),join(work,'data/abs.csv'))
 assert.throws(()=>go(work),/Link leaves the work folder/)
 const other=job('good.py');symlinkSync('../../etc',join(other,'out'))
 assert.throws(()=>go(other),/Link leaves the work folder/)
})
test('no verdict when the job already fails on good input, or cannot start',{skip},()=>{
 const work=job('good.py')
 assert.throws(()=>go(work,{output:'other.json'}),/does not finish cleanly/)
 assert.throws(()=>go(work,{command:['act-no-such-command']}),/Command not found/)
 assert.throws(()=>go(work,{modes:['nonsense']}),/Unknown mode/)
 assert.throws(()=>go(work,{input:'data/none.csv'}),/No such input/)
})
test('a job that hangs is stopped and reported',{skip},()=>{
 const work=job()
 writeFileSync(join(work,'report.py'),"import time\nif not open('data/west.csv').read(): time.sleep(60)\nopen('summary.json','w').write('1')\n")
 const r=go(work,{modes:['empty'],timeout:2000})
 assert.equal(r.results[0].timedOut,true)
 assert.match(report(r),/timed out/)
})
test('options and the command line entry',()=>{
 assert.deepEqual(parse(['--work','a','--mode','empty,missing','--','x','--json']),{command:['x','--json'],work:'a',mode:'empty,missing',modes:['empty','missing']})
 assert.throws(()=>parse(['--wrok','a']),/Unknown option/)
 const p=spawnSync(process.execPath,[here('tools/crash.mjs')],{encoding:'utf8'})
 assert.equal(p.status,1);assert.match(p.stderr,/Nothing tested/)
})
test('plugin files name the skill folder, and the skill forbids running jobs with outside effects',()=>{
 const m=JSON.parse(readFileSync(here('.claude-plugin/marketplace.json'))),p=JSON.parse(readFileSync(here('plugins/ai-crash-test/.claude-plugin/plugin.json')))
 assert.equal(m.plugins[0].name,p.name);assert.equal(p.skills,'./skills/')
 assert.equal(m.plugins[0].source,'./plugins/ai-crash-test')
 const shipped=readdirSync(here('plugins/ai-crash-test'),{recursive:true}).map(String)
 // The plugin directory takes programs only from verified organizations.
 assert.deepEqual(shipped.filter(f=>/\.\w+$/.test(f)&&!/\.(md|json|png)$/.test(f)&&!/^\.claude-plugin$/.test(f)),[])
 const icon=readFileSync(here('plugins/ai-crash-test/.claude-plugin/icon.png'))
 assert.equal(icon.toString('latin1',1,4),'PNG')
 const [w,h]=[icon.readUInt32BE(16),icon.readUInt32BE(20)]
 assert.equal(w,h);assert.ok(w>=512&&w<=2048);assert.ok(icon.length<2*1024*1024)
 const s=readFileSync(here('plugins/ai-crash-test/skills/crash-test/SKILL.md'),'utf8')
 assert.match(s,/^---\nname: crash-test\ndescription: /)
 assert.match(s,/do not run the job/)
 // The plugin directory refuses skill text that contains shell commands, so the steps are in prose.
 for(const t of [s,readFileSync(here('plugins/ai-crash-test/README.md'),'utf8')])assert.doesNotMatch(t,/```|~~~|\bnode scripts|\bnpm\b|\$[A-Z{]|https?:/)
 assert.match(s,/Never break, move or write to a file in the original folder/)
})
