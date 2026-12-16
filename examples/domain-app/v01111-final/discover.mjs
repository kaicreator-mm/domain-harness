// Prints only selected Skill locations (and optionally their text); never executes them.
import {discover,lookupComponent} from './lookup.mjs';
const args=process.argv.slice(2),read=args.includes('--read'),a=args.filter(x=>x!=='--read');
const result=a[0]==='--component'&&a.length===3?lookupComponent(a[1],a[2]):a.length===1?discover(a[0]):{status:'UNKNOWN_INTENT'};
console.log(JSON.stringify(result,(key,value)=>key==='text'&&!read?undefined:value,2));
if(result.status!=='FOUND')process.exitCode=1;
