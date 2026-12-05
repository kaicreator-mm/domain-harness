/** Cumulative business-path demo, not a second full regression matrix. */
import {intentCases} from '../native-domain-app/intent/verify.js';
import {actionCases,interactiveActionCases,managedActionCases} from '../native-domain-app/action/verify.js';
import {verifyCombined} from '../native-domain-app/combined/verify.js';
for(const i of [0,1,2]){const [name,run]=intentCases[i]!;await run();console.log(JSON.stringify({status:'PASS_CUMULATIVE_INTENT',name}));}
await verifyCombined();
console.log(JSON.stringify({status:'PASS_CUMULATIVE_QUERY_ACTION',business:'catalog + water classification',actualSqlite:true,actualAuthorizedEffect:true}));
for(const [name,run] of [actionCases[5]!,interactiveActionCases[3]!,managedActionCases[0]!]){
 await run();console.log(JSON.stringify({status:'PASS_CUMULATIVE_STATE_ACTION',name}));
}
