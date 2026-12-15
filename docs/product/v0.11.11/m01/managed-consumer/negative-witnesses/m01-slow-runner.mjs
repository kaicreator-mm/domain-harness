import {writeFileSync} from 'node:fs';import {setTimeout as sleep} from 'node:timers/promises';
const [start,late]=process.argv.slice(2);let raw='';for await(const c of process.stdin)raw+=c;const p=JSON.parse(raw);writeFileSync(start,'entered');await sleep(2000);writeFileSync(late,'late');console.log(JSON.stringify({kind:'choice',candidateId:p.candidates[0].id}));
