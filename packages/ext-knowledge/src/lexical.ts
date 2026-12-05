/** 小型内存 BM25 关键词检索。调用方提供已分词文本，保留真实文档 ID。 */
export interface TokenDocument {readonly id:string;readonly tokens:readonly string[]}
export interface LexicalMatch {readonly id:string;readonly score:number;readonly matchedTerms:readonly string[]}
export interface LexicalLimits {readonly maxDocuments:number;readonly maxTokens:number}
function token(t:unknown):t is string{return typeof t==='string'&&t.length>0&&t.length<=256;}
export class LexicalSearchElement{
  readonly #documents:{id:string;length:number;frequency:Map<string,number>}[]=[];
  readonly #df=new Map<string,number>();readonly #average:number;
  constructor(documents:readonly TokenDocument[],limits:LexicalLimits){
    if(!Number.isSafeInteger(limits.maxDocuments)||limits.maxDocuments<1||limits.maxDocuments>10000||
      !Number.isSafeInteger(limits.maxTokens)||limits.maxTokens<1||limits.maxTokens>1000000||
      !documents.length||documents.length>limits.maxDocuments)throw Error('LEXICAL_LIMIT');
    const ids=new Set<string>();let total=0;
    for(const doc of documents){
      if(typeof doc.id!=='string'||!doc.id||doc.id.length>1024||ids.has(doc.id))throw Error('LEXICAL_ID');ids.add(doc.id);
      total+=doc.tokens.length;if(total>limits.maxTokens)throw Error('LEXICAL_LIMIT');
      const frequency=new Map<string,number>();
      for(const t of doc.tokens){if(!token(t))throw Error('LEXICAL_TOKEN');frequency.set(t,(frequency.get(t)??0)+1);}
      for(const t of frequency.keys())this.#df.set(t,(this.#df.get(t)??0)+1);
      this.#documents.push({id:doc.id,length:doc.tokens.length,frequency});
    }
    this.#average=total/documents.length;
  }
  search(query:readonly string[],limit:number):LexicalMatch[]{
    if(!Number.isSafeInteger(limit)||limit<1||limit>10000||!query.length||query.length>128||!query.every(token))throw Error('LEXICAL_QUERY');
    if(this.#average===0)return [];
    const terms=[...new Set(query)],n=this.#documents.length,rows:LexicalMatch[]=[];
    for(const doc of this.#documents){
      let score=0;const matchedTerms:string[]=[];
      for(const t of terms){
        const tf=doc.frequency.get(t)??0;if(!tf)continue;
        const df=this.#df.get(t)!;
        score+=Math.log(1+(n-df+0.5)/(df+0.5))*tf*2.2/(tf+1.2*(0.25+0.75*doc.length/this.#average));
        matchedTerms.push(t);
      }
      if(matchedTerms.length)rows.push({id:doc.id,score,matchedTerms});
    }
    return rows.sort((a,b)=>b.score-a.score||(a.id<b.id?-1:a.id>b.id?1:0)).slice(0,limit);
  }
}
