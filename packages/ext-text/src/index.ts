export interface TextChunk {readonly text:string;readonly start:number;readonly end:number}
/** Normalize Unicode and line endings without case folding, diacritic stripping or language segmentation. */
export function normalizeText(text:string,maxBytes=1048576):string{
  if(!Number.isSafeInteger(maxBytes)||maxBytes<1||maxBytes>16777216||Buffer.byteLength(text)>maxBytes)throw Error('TEXT_LIMIT');
  const result=text.normalize('NFC').replace(/\r\n?/gu,'\n');
  if(Buffer.byteLength(result)>maxBytes)throw Error('TEXT_LIMIT');return result;
}
/** Chunk on Unicode grapheme boundaries (not tokens). Offsets are UTF-16 positions in original text. */
export function chunkText(text:string,maxGraphemes:number,overlap=0,maxBytes=1048576,maxChunks=4096):TextChunk[]{
  if(![maxGraphemes,maxBytes,maxChunks].every(n=>Number.isSafeInteger(n)&&n>0)||!Number.isSafeInteger(overlap)||overlap<0||overlap>=maxGraphemes||maxBytes>16777216||maxChunks>4096||Buffer.byteLength(text)>maxBytes)throw Error('TEXT_LIMIT');
  const positions:number[]=[];for(const v of new Intl.Segmenter(undefined,{granularity:'grapheme'}).segment(text))positions.push(v.index);
  positions.push(text.length);
  const out:TextChunk[]=[];let total=0;
  for(let i=0;i<positions.length-1;i+=maxGraphemes-overlap){
    if(out.length>=maxChunks)throw Error('TEXT_LIMIT');
    const start=positions[i]!,last=Math.min(i+maxGraphemes,positions.length-1),end=positions[last]!;
    const value=text.slice(start,end);total+=Buffer.byteLength(value);if(total>maxBytes*4)throw Error('TEXT_LIMIT');
    out.push({text:value,start,end});if(last===positions.length-1)break;
  }return out;
}
export {textSimilarity} from './matching.js';
