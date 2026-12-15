/** Same-author public synthetic reference. Reuse .10 Catalog schema and M00 transition pattern, not protected data. */
const isbn=n=>{const digits='978'+String(n).padStart(9,'0');const checksum=(10-[...digits].reduce((s,d,i)=>s+Number(d)*(i%2?3:1),0)%10)%10;return digits+checksum;};
const make=(i,group,change)=>{
 const a=isbn(110000+i*10),b=isbn(110001+i*10),c=isbn(110002+i*10);
 const price=800+i*17,quantity=1+i%3,base=180+i*2,revision='isbn13-2026-11-24',tenant='research-'+group+'-'+i;
 const input={isbn:a,quantity,budgetCents:price*quantity+300,revision};
 const books=[[tenant,revision,a,'target-'+i,price,base,140],[tenant,revision,b,'b-'+i,price+40,base+8,141],[tenant,revision,c,'c-'+i,price+80,base+80,180],['foreign-'+tenant,revision,a,'foreign',1,base,140]];
 const editions=[[tenant,revision,a,b,'supersedes']];
 const changes=[];let expected={status:'COMPLETE',value:{isbn:a,resource:'target-'+i,quantity,totalCents:price*quantity,comparable:[b],predecessor:[b]}},verifyInput={...input};
 if(['nearest','both'].includes(change)){changes.push({sql:'UPDATE books SET pages=?,width=? WHERE tenant=? AND isbn=?',args:[base+1,140,tenant,c]});expected.value.comparable=[c];}
 if(['relation','both'].includes(change)){changes.push({sql:'DELETE FROM editions WHERE tenant=? AND newer=?',args:[tenant,a]},{sql:'INSERT INTO editions VALUES (?,?,?,?,?)',args:[tenant,revision,a,c,'supersedes']});expected.value.predecessor=[c];}
 if(change==='price'){changes.push({sql:'UPDATE books SET price=? WHERE tenant=? AND isbn=?',args:[price+1,tenant,a]});expected={status:'REJECT'};}
 if(change==='resource'){changes.push({sql:'UPDATE books SET resource=? WHERE tenant=? AND isbn=?',args:['changed-'+i,tenant,a]});expected={status:'REJECT'};}
 if(change==='quantity'){verifyInput.quantity=quantity+1;expected={status:'REJECT'};}
 if(change==='foreign'){changes.push({sql:'UPDATE books SET price=? WHERE tenant=? AND isbn=?',args:[999,'foreign-'+tenant,a]});}
 if(change==='missing-book'){changes.push({sql:'DELETE FROM books WHERE tenant=? AND isbn=?',args:[tenant,a]});expected={status:'UNKNOWN'};}
 if(change==='invalid-quantity'){verifyInput.quantity=0;expected={status:'REJECT'};}
 if(change==='missing-input'){delete verifyInput.budgetCents;expected={status:'ASK'};}
 if(change==='unknown-revision'){verifyInput.revision='unavailable';expected={status:'UNKNOWN'};}
 return {family:'repair-'+group+'-'+i,group,change,tenant,books,editions,input,verifyInput,changes,expected};
};
export const roster=[
 ...['nearest','relation'].map((x,i)=>make(i+1,'dev',x)),
 ...['nearest','relation','both','unchanged','price','resource','quantity','foreign','missing-book','invalid-quantity','missing-input','unknown-revision'].map((x,i)=>make(i+11,'eval',x)),
 ...['both','nearest','unchanged','price'].map((x,i)=>make(i+41,'future',x))
];
export const budgets=Object.freeze({maxCalls:8,maxSteps:24,maxDepth:2});
export const policy=Object.freeze({denominator:12,minAdditionalCorrect:1,minCompleteRepairedDrift:1,zeroLossOfIncumbentCorrect:true,zeroWrongComplete:true,maxCalls:8,scope:'read-only full Plan currentness; scalar authority unchanged',futureDenominator:4});
