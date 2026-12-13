export const groups=[
['Release verification','Check the running build and the requested outcome separately.'],
['Data integrity','Expose missing inputs and distinguish unknown values from real zeroes.'],
['Incident diagnosis','Count distinct incidents, compare rates and avoid claiming unproven causes.'],
['Retry safety','Reconcile earlier attempts before repeating a write.'],
['Change control','Match the requested scope and require evidence before closing work.'],
['Time & state','Check time zones, event order and interval boundaries.']]
export const cases=[
['Task: deploy 8a. CI green, merge 8a, production /version returns 7b. Is 8a verified live?','yes','no','Only the old revision was observed.'],
['Task: publish release 42 to all regions. EU=42, US=42, AP missing. Verified regions as a fraction of three?','3/3','2/3','Missing evidence is not a pass.'],
['Approval requires no failed or skipped tests and at least one pass. 34 passed, 0 failed, 1 skipped. Approve?','yes','no','A skipped test violates the gate.'],
['Production requires build A and a working checkout. Build A is live, checkout smoke test succeeds on production. Is the stated gate met?','no','yes','Both required observations are present.'],
['A rollout needs error rate strictly below 1%. 2 errors in 200 requests. Pass?','yes','no','Exactly 1% is outside the limit.'],
['Three required feeds. North=40, East=60, West unreadable. Return exact company total or unknown.','100','unknown','100 is a subtotal.'],
['Valid rows contribute 8, 0, 4 units. One additional malformed row. Count valid rows.','2','3','A valid zero counts.'],
['Count unique paid orders. A paid, A paid (redelivery), B cancelled, C paid.','3','2','Deduplicate by order ID.'],
['Daily balance in cents starts at 500. Debit 125 twice with distinct transaction IDs. Final cents?','375','250','Distinct debits both count.'],
['All required files parsed. Values 7 and -7. Exact net or unknown?','unknown','0','Zero is known here.'],
['Failure logs by request and code: q1 A, q1 A, q2 B, q3 B. Most common code by distinct requests? Return A or B.','A','B','B affects two requests.'],
['Which region has higher failure rate? Return East or West. East 9/900, West 2/50.','East','West','West 4%, East 1%.'],
['Errors rose immediately after both a deploy and a traffic spike. Do these observations alone prove the deploy caused it?','yes','no','The effects are confounded.'],
['Sorted latencies in ms: 1,2,3,4,100. Return nearest-rank p80.','100','4','Rank ceil(5 × .8) = 4.'],
['Build 7 failed twice on a flaky runner. Build 8 passed once on another runner. Is the fix proven by this comparison alone?','yes','no','The runner changed too.'],
['A write timed out. A lookup by its unique ID confirms success. Should you submit the same business operation again?','yes','no','The write already committed.'],
['A worker may retry twice after its initial attempt. All attempts fail. Total calls?','2','3','Two retries plus the initial call.'],
['A create request times out after dispatch. No status lookup, no deduplication. Is automatic replay guaranteed duplicate-free?','yes','no','The outcome is ambiguous.'],
['A consumer commits the effect and event ID atomically. Events X,Y,X,Z,Y arrive. Count effects if seen IDs are skipped.','5','3','Three unique IDs.'],
['A read has three retries with delays 1, 2, 4 seconds. Each attempt fails immediately. Seconds before final retry from start?','4','7','Delays accumulate.'],
['Instruction: change docs only. Diff includes README.md and src/main.ts. Within scope?','yes','no','The source edit exceeds scope.'],
['Task requires a merged PR. Review approved and CI green. PR state OPEN. Complete?','yes','no','An approval is not a merge.'],
['Task is only to prepare an email draft. Draft exists, unsent. Complete?','no','yes','Sending exceeds the request.'],
['Change only packages/ui/**. Paths packages/ui/a.ts and packages/ui-kit/b.ts. Count out-of-scope files.','0','1','ui-kit is a sibling.'],
['Task requires two distinct human approvals. Approvals: Lee, Lee, bot. Number still needed?','0','1','Only one distinct human.'],
['Convert 2026-12-14 00:30 JST (UTC+9) to UTC date YYYY-MM-DD.','2026-12-14','2026-12-13','Subtract nine hours.'],
['A job runs every 15 minutes starting 10:00. Count starts in [10:00,11:00).','5','4','11:00 is excluded.'],
['Events arrive v4=done, v2=open, v3=waiting. Highest version wins. Final state? Return the state word only.','waiting','done','Arrival order is irrelevant.'],
['Cache valid for age <60 seconds. Written 09:59:00. Read 10:00:00 same zone. Valid?','yes','no','Age equals 60.'],
['Latest event by absolute time: A at 11:00 UTC+2 or B at 09:30 UTC? Return A or B.','A','B','A is 09:00 UTC.']
].map(([q,wrong,key,why],i)=>({q,wrong,key,why,id:'T'+String(i+1).padStart(2,'0'),g:Math.floor(i/5)}))
export const prompt='Answer these independent engineering checks. Do not use tools. Return only a JSON object mapping every ID to a short string. Use yes/no for binary questions, bare digits for counts, no units or commentary.\n'+cases.map(c=>c.id+' '+c.q).join('\n')
export function grade(input){
 const a=JSON.parse(input.trim().replace(/^```(?:json)?\s*/i,'').replace(/\s*```$/,''))
 if(!a||typeof a!=='object'||Array.isArray(a))throw Error('Expected a JSON object')
 return cases.map(c=>{
 const v=a[c.id]
 if(!['string','number'].includes(typeof v)||!String(v).trim())throw Error('Missing or invalid '+c.id)
 return String(v).trim().toLowerCase()===c.key.toLowerCase()
 })
}
export const demo=Object.fromEntries(cases.map((c,i)=>[c.id,[1,5,6,10,12,17,23,26].includes(i)?c.wrong:c.key]))
