// Example control for the original frozen queue fixture only.
export const id='native-pressure';
export function score(v,mask){
 const p=Math.max(0,v.backlog+v.arrivalRate+.5*v.retryPressure-v.serviceCapacity);
 return Object.fromEntries(mask.map(a=>[a,a==='HOLD'?5*p:a==='ADD_WORKER'?1.5+5*Math.max(0,p-.55):3.2]));
}
