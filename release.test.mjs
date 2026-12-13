import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync,readdirSync,statSync} from 'node:fs'
import {join} from 'node:path'
import {fileURLToPath} from 'node:url'
import {spawnSync} from 'node:child_process'
import {existsSync} from 'node:fs'

const root=fileURLToPath(new URL('.',import.meta.url))
const read=p=>readFileSync(join(root,p),'utf8')
const DEMO='https://rick-orphen.github.io/ai-crash-test/'

test('MIT license file and package metadata agree',()=>{
 const license=read('LICENSE')
 assert.match(license,/^MIT License\n/)
 assert.match(license,/Copyright \(c\) 2026 RICK ORPHEN/)
 assert.equal(JSON.parse(read('package.json')).license,'MIT')
})

test('README links the live diagnostic first and drops preview wording',()=>{
 const en=read('README.md'),ja=read('README.ja.md')
 const top=en.split('\n').slice(0,8).join('\n')
 assert.ok(top.includes(DEMO),'demo URL near the top of README.md')
 assert.ok(ja.includes(DEMO),'demo URL in README.ja.md')
 for(const t of [en,ja]){
  assert.doesNotMatch(t,/License selection pending|Preview build/i)
  assert.match(t,/MIT/)
 }
})

test('README asks for a star exactly once and never gates results on it',()=>{
 const en=read('README.md')
 assert.equal((en.match(/\bstar\b/gi)||[]).length,1)
 assert.match(en,/next implementation task/i)
 assert.doesNotMatch(en,/star (to|for) (see|unlock|view)/i)
})

test('npm is not advertised before the package name is secured',()=>{
 for(const p of ['README.md','README.ja.md'])assert.doesNotMatch(read(p),/\bnpx\b|npm i(nstall)? /)
 assert.equal(JSON.parse(read('package.json')).private,true)
})

test('failure report template requires the reproduction fields',()=>{
 const t=read('.github/ISSUE_TEMPLATE/failure-report.yml')
 for(const id of ['model','client_version','question_id','actual_answer','expected_answer']){
  const block=t.split(/\n  - type: /).find(b=>b.includes('id: '+id))
  assert.ok(block,'field '+id)
  assert.match(block,/required: true/,'field '+id+' is required')
 }
 assert.match(t,/personal|customer/i)
 assert.match(t,/credential|secret/i)
})

test('published tree holds no logs, results, env files or internal notes',()=>{
 const files=publishable()
 for(const f of files){
  assert.doesNotMatch(f,/\.(log|env)$|^\.env|(^|\/)(codex|claude|grade|demo)-\d+\.(html|json)$|SHADOW|LAUNCH/i,f)
  if(f==='release.test.mjs')continue
  const s=readFileSync(join(root,f),'utf8')
  assert.doesNotMatch(s,/(ghp_|gho_|ghs_|github_pat_|sk-[A-Za-z0-9]{20}|xox[bp]-|AKIA[0-9A-Z]{16})/,'secret-like string in '+f)
  assert.doesNotMatch(s,/\.fleet\/|_fleet|keyless|riku@/i,'internal reference in '+f)
 }
})

// Files that would be published: everything git tracks plus anything not yet ignored.
// Local outputs that .gitignore excludes (demo-*.html, *.json from a CLI run) are not part of it.
// Without git (a downloaded zip) every file on disk is checked.
function publishable(){
 const git=spawnSync('git',['ls-files','-z','--cached','--others','--exclude-standard'],{cwd:root,encoding:'utf8'})
 if(git.status===0&&existsSync(join(root,'.git')))return git.stdout.split('\0').filter(f=>f&&existsSync(join(root,f)))
 const files=[]
 const walk=d=>{for(const n of readdirSync(join(root,d))){if(n==='.git'||n==='node_modules')continue;const p=d?d+'/'+n:n;statSync(join(root,p)).isDirectory()?walk(p):files.push(p)}}
 walk('')
 return files
}

test('CLI and demo outputs are ignored by git, so running the demo before the tests is safe',{skip:!existsSync(join(root,'.git'))&&'not a git checkout'},()=>{
 const r=spawnSync('git',['check-ignore','demo-1797000000000.html','demo-1797000000000.json','codex-1797000000000.json','claude-1797000000000.html'],{cwd:root,encoding:'utf8'})
 assert.equal(r.stdout.trim().split('\n').length,4,r.stdout+r.stderr)
 assert.equal(spawnSync('git',['check-ignore','-q','template.html'],{cwd:root}).status,1,'template.html must stay tracked')
})

test('text files keep LF line endings on every platform',()=>{
 const a=read('.gitattributes')
 assert.match(a,/^\* text=auto eol=lf$/m)
})
