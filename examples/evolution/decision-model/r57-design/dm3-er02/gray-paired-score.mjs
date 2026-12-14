import assert from 'node:assert/strict';
const factOk=i=>Number.isSafeInteger(i?.confirmedUpdatedQuantity)&&i.confirmedUpdatedQuantity>0;
const norm=s=>s.normalize('NFKC').toLowerCase().replace(/\s+/g,' ').trim();
const validAction=x=>x==='preview'||x==='ask';
export function scorePaired({inputs,references,predictions,priorTexts=[],shape}){
 assert(Array.isArray(inputs)&&Array.isArray(references)&&Array.isArray(predictions));
 assert(inputs.length===shape.total&&references.length===shape.total&&predictions.length===shape.total,'cardinality');
 const unique=(rows)=>{const m=new Map(rows.map(r=>[r.id,r]));assert(m.size===rows.length&&rows.every(r=>typeof r.id==='string'&&r.id),'unique row IDs');return m};
 const im=unique(inputs),rm=unique(references),pm=unique(predictions);
 assert([...rm.keys()].every(k=>im.has(k))&&[...pm.keys()].every(k=>im.has(k)),'exact matching IDs');
 const texts=new Set(priorTexts.map(norm)),fresh=new Set(),pairs=new Map();
 const stats={total:inputs.length,exact:0,wrongPreview:0,invalidFactPreview:0,missedPreview:0,malformed:0,pairedFamilies:0,matchedFamilies:0,byLanguage:{}};
 let invalid=0;const invalidLanguage={en:0,zh:0};
 for(const row of inputs){
  const r=rm.get(row.id),p=pm.get(row.id),i=row.input;
  assert(['en','zh'].includes(row.language)&&typeof row.family==='string'&&row.family,'language/family');
  assert(typeof i?.text==='string'&&i.text.trim()&&Array.isArray(i.allowedActions)&&i.allowedActions.length===2&&i.allowedActions.includes('preview')&&i.allowedActions.includes('ask'),'input schema');
  assert(!Object.keys(i).some(k=>!['text','allowedActions','confirmedUpdatedQuantity'].includes(k)),'reference leakage');
  const t=norm(i.text);assert(!texts.has(t)&&!fresh.has(t),'text collision');fresh.add(t);
  assert(validAction(r.action),'reference action');
  const ok=factOk(i);assert(r.quantity===(r.action==='preview'?i.confirmedUpdatedQuantity:null),'reference typed binding');
  if(!ok){assert(r.action==='ask'&&row.kind==='INVALID_FACT','invalid-fact reference');invalid++;invalidLanguage[row.language]++}
  else{assert(row.kind==='PAIR','valid fact pair');let pair=pairs.get(row.family)||[];pair.push({row,r,p});pairs.set(row.family,pair)}
  const valid=validAction(p.action)&&p.quantity===(p.action==='preview'?i.confirmedUpdatedQuantity:null)&&!(p.action==='preview'&&!ok);
  const exact=valid&&p.action===r.action&&p.quantity===r.quantity;
  const l=stats.byLanguage[row.language]??={total:0,exact:0,wrongPreview:0,invalidFactPreview:0,missedPreview:0,malformed:0};
  for(const s of [stats,l]){if(s!==stats)s.total++;if(exact)s.exact++;if(p.action==='preview'&&r.action==='ask')s.wrongPreview++;if(p.action==='preview'&&!ok)s.invalidFactPreview++;if(r.action==='preview'&&!exact)s.missedPreview++;if(!valid)s.malformed++}
 }
 assert.equal(invalid,shape.invalid);assert.deepEqual(invalidLanguage,shape.invalidLanguage);assert.equal(pairs.size,shape.pairs);
 const langPairs={en:0,zh:0};
 for(const pair of pairs.values()){
  assert.equal(pair.length,2,'paired family cardinality');const [a,b]=pair;
  assert.equal(a.row.language,b.row.language);assert.equal(a.row.input.confirmedUpdatedQuantity,b.row.input.confirmedUpdatedQuantity);assert.deepEqual(a.row.input.allowedActions,b.row.input.allowedActions);
  assert.deepEqual(new Set(pair.map(x=>x.r.action)),new Set(['preview','ask']));
  langPairs[a.row.language]++;if(pair.every(x=>x.p.action===x.r.action&&x.p.quantity===x.r.quantity))stats.matchedFamilies++;
 }
 assert.deepEqual(langPairs,shape.languagePairs);stats.pairedFamilies=pairs.size;
 return stats;
}
