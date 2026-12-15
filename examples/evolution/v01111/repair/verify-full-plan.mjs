/** Read-only full Plan consumer policy. Existing scalar reservation guard is unchanged.
 * Requires the host's current authorized snapshot throughout this bounded task.
 */
export async function verifyFullPlan(root,catalog,input,prior){
 const scalar=await root.invokeOutcome(()=>catalog.verifyCurrent(input,prior));
 if(scalar.status!=='COMPLETE')return scalar;
 const current=await catalog.planIn(root,input);
 if(current.status!=='COMPLETE')return current;
 const v=current.value,p=scalar.value;
 if(v.isbn!==p.isbn||v.resource!==p.resource||v.quantity!==p.quantity||v.totalCents!==p.totalCents||v.rule.source.revision!==p.rule.source.revision)
  return {status:'REJECT',reason:{code:'CATALOG_PLAN_NOT_CURRENT',message:'Current scalar identity changed'}};
 // The full current read-only plan is the output, not stale advisory fields.
 return root.invokeOutcome(()=>catalog.verifyCurrent(input,v));
}
