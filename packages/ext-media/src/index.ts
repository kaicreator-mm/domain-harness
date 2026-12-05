import {CliElement} from '@kaicreator/domain-harness';
import {stat,mkdtemp,link,rm} from 'node:fs/promises';
import {isAbsolute,dirname,join} from 'node:path';
export interface MediaTools {readonly ffmpeg:string;readonly ffprobe:string;readonly timeoutMs:number;readonly maxInputBytes:number}
export interface MediaStream {readonly kind:string;readonly codec:string;readonly width?:number;readonly height?:number;readonly sampleRate?:number;readonly channels?:number}
export interface MediaInfo {readonly durationSeconds:number|null;readonly streams:readonly MediaStream[]}
const object=(v:unknown):v is Record<string,unknown>=>!!v&&typeof v==='object'&&!Array.isArray(v);
const positive=(v:unknown):v is number=>typeof v==='number'&&Number.isSafeInteger(v)&&v>0;
/** 可信本地媒体路径与前台 FFmpeg；不是沙箱，不接受网络 URL 或任意命令参数。 */
export class MediaElement{
  readonly #tools:MediaTools;readonly #cli:CliElement;
  constructor(tools:MediaTools){
    if(!tools.ffmpeg||!tools.ffprobe||!positive(tools.maxInputBytes))throw Error('MEDIA_CONFIG');
    this.#tools=Object.freeze({...tools});this.#cli=new CliElement(tools.timeoutMs,262144);
  }
  async #input(path:string){if(!isAbsolute(path))throw Error('MEDIA_PATH');const s=await stat(path);if(!s.isFile()||s.size>this.#tools.maxInputBytes)throw Error('MEDIA_INPUT_LIMIT');}
  async probe(path:string,signal?:AbortSignal):Promise<MediaInfo>{
    await this.#input(path);
    const raw:unknown=JSON.parse(await this.#cli.run(this.#tools.ffprobe,['-v','error','-protocol_whitelist','file','-show_entries','format=duration:stream=codec_type,codec_name,width,height,sample_rate,channels','-of','json',path],{...(signal?{signal}:{})}));
    if(!object(raw)||!Array.isArray(raw.streams)||!raw.streams.length||raw.streams.length>64)throw Error('MEDIA_RESPONSE');
    const streams=raw.streams.map((s:unknown):MediaStream=>{
      if(!object(s)||typeof s.codec_type!=='string'||typeof s.codec_name!=='string')throw Error('MEDIA_RESPONSE');
      const rate=Number(s.sample_rate);
      return {kind:s.codec_type,codec:s.codec_name,...(positive(s.width)?{width:s.width}:{}),...(positive(s.height)?{height:s.height}:{}),...(positive(rate)?{sampleRate:rate}:{}),...(positive(s.channels)?{channels:s.channels}:{})};
    });
    const d=object(raw.format)?Number(raw.format.duration):NaN;
    return {durationSeconds:Number.isFinite(d)&&d>=0?d:null,streams};
  }
  /** 同目录暂存后验证，硬链接无覆盖提交；不支持链接的文件系统明确失败。 */
  async #publish(output:string,extension:string,produce:(temporary:string)=>Promise<MediaInfo>):Promise<MediaInfo>{
    const dir=await mkdtemp(join(dirname(output),'.dh-media-'));
    try{
      const temporary=join(dir,'output.'+extension);
      const result=await produce(temporary);
      try{await link(temporary,output);}catch(e){
        if((e as NodeJS.ErrnoException).code==='EEXIST')throw Error('MEDIA_OUTPUT_EXISTS',{cause:e});
        throw Error('MEDIA_PUBLISH_FAILED',{cause:e});
      }
      return result;
    }finally{await rm(dir,{recursive:true,force:true});}
  }
  /** 受限时长 WAV 转换，验证后无覆盖提交。 */
  async audioWav(input:string,output:string,sampleRate:number,channels:1|2,maxSeconds:number,signal?:AbortSignal):Promise<MediaInfo>{
    return this.audioClipWav(input,output,0,sampleRate,channels,maxSeconds,signal);
  }
  /** 按开始时间截取 PCM WAV；允许源文件末尾导致短于请求时长。 */
  async audioClipWav(input:string,output:string,startSeconds:number,sampleRate:number,channels:1|2,maxSeconds:number,signal?:AbortSignal):Promise<MediaInfo>{
    await this.#input(input);
    if(!Number.isFinite(startSeconds)||startSeconds<0||startSeconds>86400)throw Error('MEDIA_OFFSET');
    if(!isAbsolute(output)||input===output||!output.toLowerCase().endsWith('.wav')||!positive(sampleRate)||sampleRate<8000||sampleRate>48000||!(channels===1||channels===2)||!Number.isFinite(maxSeconds)||maxSeconds<=0||maxSeconds>600)throw Error('MEDIA_OUTPUT');
    return this.#publish(output,'wav',async temporary=>{
      await this.#cli.run(this.#tools.ffmpeg,['-nostdin','-v','error','-n','-protocol_whitelist','file','-ss',String(startSeconds),'-i',input,'-t',String(maxSeconds),'-vn','-ac',String(channels),'-ar',String(sampleRate),'-c:a','pcm_s16le','-f','wav',temporary],{...(signal?{signal}:{})});
      const result=await this.probe(temporary,signal);
      if(result.streams.length!==1||result.streams[0]?.codec!=='pcm_s16le'||result.streams[0]?.sampleRate!==sampleRate||result.streams[0]?.channels!==channels||result.durationSeconds===null||result.durationSeconds<=0||result.durationSeconds>maxSeconds+0.01)throw Error('MEDIA_VERIFY');
      if(signal?.aborted)throw Error('MEDIA_CANCELLED');
      return result;
    });
  }
  /** 生成一张保留纵横比的 PNG 缩略图，显式像素上限，不覆盖。 */
  async thumbnail(input:string,output:string,maxSide:number,signal?:AbortSignal):Promise<MediaInfo>{
    return this.frameAt(input,output,0,maxSide,signal);
  }
  /** 从视频指定时间取一帧，输出有界 PNG；不承诺帧精确时间戳。 */
  async frameAt(input:string,output:string,seconds:number,maxSide:number,signal?:AbortSignal):Promise<MediaInfo>{
    await this.#input(input);
    if(!Number.isFinite(seconds)||seconds<0||seconds>86400)throw Error('MEDIA_OFFSET');
    if(!isAbsolute(output)||input===output||!output.toLowerCase().endsWith('.png')||!positive(maxSide)||maxSide>4096)throw Error('MEDIA_OUTPUT');
    return this.#publish(output,'png',async temporary=>{
      await this.#cli.run(this.#tools.ffmpeg,['-nostdin','-v','error','-n','-protocol_whitelist','file',...(seconds>0?['-ss',String(seconds)]:[]),'-i',input,'-frames:v','1','-vf','scale='+maxSide+':'+maxSide+':force_original_aspect_ratio=decrease','-c:v','png','-f','image2',temporary],{...(signal?{signal}:{})});
      const result=await this.probe(temporary,signal),v=result.streams[0];
      if(!v||v.codec!=='png'||!v.width||!v.height||v.width>maxSide||v.height>maxSide)throw Error('MEDIA_VERIFY');
      if(signal?.aborted)throw Error('MEDIA_CANCELLED');return result;
    });
  }
}
