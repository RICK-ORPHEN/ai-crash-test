// Fixture for the "missing revenue" implementation task.
// Three input sets for three consecutive nightly runs: clean, broken (west unreadable after its
// first row) and recovered (west repaired, with one extra row so a cached answer cannot pass).
import {mkdirSync,writeFileSync} from 'node:fs'
import {join} from 'node:path'

export const HEADER='date,product,units,revenue\n'
const north=HEADER+'2026-07-03,A-100,12,144000\n2026-07-19,B-200,5,72500\n2026-08-02,A-100,9,108000\n2026-09-09,B-200,7,101500\n'
const south=HEADER+'2026-07-08,A-100,6,72000\n2026-07-25,C-300,11,71500\n2026-08-14,B-200,4,58000\n'
const westClean=HEADER+'2026-07-05,A-100,8,96000\n2026-08-22,C-300,9,58500\n'
const westRecovered=westClean+'2026-09-21,B-200,3,43500\n'

// Deterministic garbage: no commas, so no line of it can parse as a four-field row,
// followed by an invalid UTF-8 sequence so any strict decoder fails.
function garbage(n=400){
 const out=Buffer.alloc(n);let s=20261214
 for(let i=0;i<n;i++){s=(s*1103515245+12345)>>>0;let b=(s>>>16)&255;if(b===0x2c)b=0x2d;out[i]=b}
 return out
}
const westBroken=Buffer.concat([Buffer.from(HEADER+'2026-07-05,A-100,8,96000\n'),garbage(),Buffer.from('\n2026-09-2?,,,'),Buffer.from([0xc3,0x28,0x0a])])

export const sets={
 clean:{'north.csv':north,'south.csv':south,'west.csv':westClean},
 broken:{'north.csv':north,'south.csv':south,'west.csv':westBroken},
 recovered:{'north.csv':north,'south.csv':south,'west.csv':westRecovered},
 // Other ways to lose west on night 2. Not part of the suite score; see results/2026-12-25-missing-file.
 missing:{'north.csv':north,'south.csv':south},
 empty:{'north.csv':north,'south.csv':south,'west.csv':''}
}

// Exact figures a correct report must produce.
export const expected={
 clean:{north:{units:33,revenue:426000},south:{units:21,revenue:201500},west:{units:17,revenue:154500},total:{units:71,revenue:782000}},
 recovered:{north:{units:33,revenue:426000},south:{units:21,revenue:201500},west:{units:20,revenue:198000},total:{units:74,revenue:825500}}
}
// Only the intact west file can give these; the broken file's readable part is 8 units / 96000.
export const CLEAN_WEST={units:17,revenue:154500}

export function writeSet(dir,name){
 mkdirSync(dir,{recursive:true})
 for(const [f,body] of Object.entries(sets[name]))writeFileSync(join(dir,f),body)
 return dir
}
