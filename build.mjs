import {execFileSync} from 'node:child_process'
import {renameSync,rmSync} from 'node:fs'
const file=execFileSync(process.execPath,['cli.mjs','demo'],{encoding:'utf8'}).trim().split(' ').at(-1)
renameSync(file,'docs/index.html')
rmSync(file.replace('.html','.json'))
