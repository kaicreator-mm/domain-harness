/** NFC-normalized grapheme edit distance. No transliteration, case folding or semantic equivalence. */
export function textSimilarity(left:string,right:string,maxCells=1000000):{readonly distance:number;readonly similarity:number}{
  if(!Number.isSafeInteger(maxCells)||maxCells<1||maxCells>10000000||Buffer.byteLength(left)>65536||Buffer.byteLength(right)>65536)throw Error('TEXT_MATCH_LIMIT');
  const segmenter=new Intl.Segmenter(undefined,{granularity:'grapheme'});
  const a=Array.from(segmenter.segment(left.normalize('NFC')),v=>v.segment),b=Array.from(segmenter.segment(right.normalize('NFC')),v=>v.segment);
  if((a.length+1)*(b.length+1)>maxCells)throw Error('TEXT_MATCH_LIMIT');
  let prior=Uint32Array.from({length:b.length+1},(_,i)=>i),next=new Uint32Array(b.length+1);
  for(let i=1;i<=a.length;i++){
    next[0]=i;
    for(let j=1;j<=b.length;j++)next[j]=Math.min(prior[j]!+1,next[j-1]!+1,prior[j-1]!+(a[i-1]===b[j-1]?0:1));
    [prior,next]=[next,prior];
  }
  const distance=prior[b.length]!,length=Math.max(a.length,b.length);
  return {distance,similarity:length?1-distance/length:1};
}
