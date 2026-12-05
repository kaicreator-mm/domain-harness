import {createConnection, type Socket} from 'node:net';
import {createSocket, type Socket as DatagramSocket, type RemoteInfo} from 'node:dgram';
/** Bounded local transport; successful send is not evidence of remote receipt. */
export interface NetworkLimits {readonly maxBytes:number;readonly timeoutMs:number}
function limits(l:NetworkLimits):NetworkLimits{
  if(!Number.isSafeInteger(l.maxBytes)||l.maxBytes<1||l.maxBytes>16*1024*1024||
     !Number.isSafeInteger(l.timeoutMs)||l.timeoutMs<1||l.timeoutMs>120000)throw Error('NETWORK_LIMIT');
  return Object.freeze({...l});
}
function port(n:number,zero=false){if(!Number.isInteger(n)||n<(zero?0:1)||n>65535)throw Error('NETWORK_PORT');}
function operation<T>(ms:number,signal:AbortSignal|undefined,start:(done:(error:Error|null,value?:T)=>void)=>()=>void,onAbort:()=>void):Promise<T>{
  if(signal?.aborted)return Promise.reject(Error('NETWORK_CANCELLED'));
  return new Promise<T>((resolve,reject)=>{
    let settled=false,cleanup=()=>{};
    const finish=(error:Error|null,value?:T)=>{
      if(settled)return;settled=true;clearTimeout(timer);signal?.removeEventListener('abort',abort);cleanup();
      if(error)reject(error);else resolve(value as T);
    };
    const abort=()=>{finish(Error('NETWORK_CANCELLED'));onAbort();};
    const timer=setTimeout(()=>{finish(Error('NETWORK_TIMEOUT'));onAbort();},ms);
    signal?.addEventListener('abort',abort,{once:true});
    try{cleanup=start(finish);if(settled)cleanup();}catch(e){finish(e instanceof Error?e:Error('NETWORK_FAILED'));onAbort();}
  });
}
/** One bounded TCP byte stream. Reads return chunks, not application messages.
 * Host owns endpoint trust and framing. Timeout/cancel closes the connection.
 */
export class TcpElement {
  readonly #limits:NetworkLimits;
  #socket:Socket|undefined;#busy=false;#closed=false;#eof=false;
  constructor(l:NetworkLimits){this.#limits=limits(l);}
  async connect(host:string,remotePort:number,signal?:AbortSignal):Promise<void>{
    port(remotePort);if(!host||this.#socket||this.#closed||this.#busy)throw Error('TCP_STATE');
    this.#busy=true;
    try{await operation<void>(this.#limits.timeoutMs,signal,done=>{
      const s=createConnection({host,port:remotePort});this.#socket=s;s.pause();
      const error=()=>done(Error('TCP_CONNECT_FAILED'));
      const connected=()=>done(null);
      s.on('error',()=>{this.close();});
      s.once('end',()=>{this.#eof=true;});
      s.once('error',error);s.once('connect',connected);
      return ()=>{s.off('error',error);s.off('connect',connected);};
    },()=>this.close());}catch(e){this.close();throw e;}finally{this.#busy=false;}
  }
  async send(data:Uint8Array,signal?:AbortSignal):Promise<void>{
    const s=this.#ready();if(data.byteLength>this.#limits.maxBytes)throw Error('NETWORK_LIMIT');
    this.#busy=true;
    try{await operation<void>(this.#limits.timeoutMs,signal,done=>{
      const ended=()=>done(Error('TCP_CLOSED'));s.once('close',ended);
      s.write(Buffer.from(data),e=>done(e?Error('TCP_SEND_FAILED'):null));
      return ()=>{s.off('close',ended);};
    },()=>this.close());}finally{this.#busy=false;}
  }
  async receive(signal?:AbortSignal):Promise<Uint8Array|null>{
    if(signal?.aborted)throw Error('NETWORK_CANCELLED');
    if(this.#eof&&!this.#closed&&!this.#busy)return null;
    const s=this.#ready();this.#busy=true;
    try{return await operation<Uint8Array|null>(this.#limits.timeoutMs,signal,done=>{
      const read=()=>{const b=s.read(Math.min(s.readableLength,this.#limits.maxBytes));if(b!==null)done(null,new Uint8Array(b));};
      const end=()=>done(null,null),closed=()=>done(Error('TCP_CLOSED'));
      s.on('readable',read);s.once('end',end);s.once('close',closed);
      if(s.readableEnded)end();else if(s.readableLength>0)read();
      return ()=>{s.off('readable',read);s.off('end',end);s.off('close',closed);};
    },()=>this.close());}finally{this.#busy=false;}
  }
  #ready():Socket{const s=this.#socket;if(!s||s.destroyed||s.connecting||this.#busy||this.#closed)throw Error('TCP_STATE');return s;}
  close():void{this.#closed=true;this.#socket?.destroy();}
}
export interface Datagram {readonly data:Uint8Array;readonly address:string;readonly port:number}
/** IPv4 UDP datagrams. Bounded inbox; overflow drops new datagrams and is observable.
 * No reliability, ordering, authentication, retransmission or remote receipt promise.
 */
export class UdpElement {
  readonly #limits:NetworkLimits;
  readonly #socket:DatagramSocket;
  readonly #queue:Datagram[]=[];
  #waiter:((error:Error|null,value?:Datagram)=>void)|undefined;
  #bound=false;#closed=false;#busy=false;#sending=false;#dropped=0;
  constructor(l:NetworkLimits,private readonly maxQueued=16){
    this.#limits=limits(l);if(!Number.isSafeInteger(maxQueued)||maxQueued<1||maxQueued>64||l.maxBytes>65507)throw Error('UDP_LIMIT');
    this.#socket=createSocket('udp4');
    this.#socket.on('error',()=>this.close());
    this.#socket.on('message',(data:Buffer,info:RemoteInfo)=>{
      if(this.#closed)return;
      if(data.length>this.#limits.maxBytes){this.#dropped++;return;}
      const value={data:new Uint8Array(data),address:info.address,port:info.port};
      if(this.#waiter){this.#waiter(null,value);return;}
      if(this.#queue.length>=this.maxQueued){this.#dropped++;return;}this.#queue.push(value);
    });
  }
  get dropped():number{return this.#dropped;}
  async bind(localPort=0,address='127.0.0.1',signal?:AbortSignal):Promise<number>{
    port(localPort,true);if(this.#bound||this.#closed||this.#busy)throw Error('UDP_STATE');this.#busy=true;
    try{return await operation<number>(this.#limits.timeoutMs,signal,done=>{
      const listening=()=>{this.#bound=true;done(null,this.#socket.address().port);};
      const closed=()=>done(Error('UDP_CLOSED'));
      this.#socket.once('listening',listening);this.#socket.once('close',closed);
      this.#socket.bind(localPort,address);
      return ()=>{this.#socket.off('listening',listening);this.#socket.off('close',closed);};
    },()=>this.close());}catch(e){this.close();throw e;}finally{this.#busy=false;}
  }
  async send(data:Uint8Array,address:string,remotePort:number,signal?:AbortSignal):Promise<void>{
    port(remotePort);if(!this.#bound||this.#closed||this.#sending||!address)throw Error('UDP_STATE');
    if(data.byteLength>this.#limits.maxBytes)throw Error('NETWORK_LIMIT');
    this.#sending=true;
    try{await operation<void>(this.#limits.timeoutMs,signal,done=>{
      const closed=()=>done(Error('UDP_CLOSED'));this.#socket.once('close',closed);
      this.#socket.send(Buffer.from(data),remotePort,address,e=>done(e?Error('UDP_SEND_FAILED'):null));
      return ()=>{this.#socket.off('close',closed);};
    },()=>this.close());}finally{this.#sending=false;}
  }
  async receive(signal?:AbortSignal):Promise<Datagram>{
    if(!this.#bound||this.#closed||this.#waiter)throw Error('UDP_STATE');
    if(signal?.aborted)throw Error('NETWORK_CANCELLED');
    const queued=this.#queue.shift();if(queued)return queued;
    return operation<Datagram>(this.#limits.timeoutMs,signal,done=>{
      this.#waiter=done;return ()=>{this.#waiter=undefined;};
    },()=>{});
  }
  close():void{
    if(this.#closed)return;this.#closed=true;
    this.#waiter?.(Error('UDP_CLOSED'));this.#queue.length=0;
    try{this.#socket.close();}catch{/* never bound or already closed */}
  }
}

export type WebSocketMessage=string|Uint8Array;
/** 原生 WebSocket 客户端：应用层队列和消息限制，底层解码内存由 Node 管理。
 * 可信端点；不提供服务端、自动重连、远端送达确认或硬解码内存上限。
 */
export class WebSocketElement{
  readonly #limits:NetworkLimits;readonly #queue:WebSocketMessage[]=[];
  #socket:WebSocket|undefined;#waiting:((error:Error|null,value?:WebSocketMessage)=>void)|undefined;
  #closed=false;#connected=false;#peerEnded=false;#failed:string|undefined;
  constructor(l:NetworkLimits,private readonly maxQueued=16){
    this.#limits=limits(l);
    if(!Number.isSafeInteger(maxQueued)||maxQueued<1||maxQueued>64||maxQueued*l.maxBytes>32*1024*1024)throw Error('WEBSOCKET_LIMIT');
  }
  async connect(endpoint:string,signal?:AbortSignal):Promise<void>{
    const url=new URL(endpoint);
    if(!['ws:','wss:'].includes(url.protocol)||url.username||url.password||url.hash||this.#socket||this.#closed)throw Error('WEBSOCKET_STATE');
    try{await operation<void>(this.#limits.timeoutMs,signal,done=>{
      const ws=new WebSocket(url);this.#socket=ws;ws.binaryType='arraybuffer';
      const opened=()=>{this.#connected=true;done(null);};
      const failed=()=>{this.#failed='WEBSOCKET_FAILED';done(Error(this.#failed));this.close();};
      const ended=(event:CloseEvent)=>{
        done(Error('WEBSOCKET_CLOSED'));
        if(this.#closed)return;
        this.#peerEnded=true;
        if(!event.wasClean||event.code!==1000){this.#failed='WEBSOCKET_FAILED';this.#queue.length=0;}
        this.#waiting?.(Error(this.#failed??'WEBSOCKET_CLOSED'));
      };
      ws.addEventListener('open',opened,{once:true});
      ws.addEventListener('error',failed);ws.addEventListener('close',ended,{once:true});
      ws.addEventListener('message',event=>{
        if(this.#closed||this.#peerEnded)return;
        const raw:unknown=event.data;
        const message=typeof raw==='string'?raw:raw instanceof ArrayBuffer?new Uint8Array(raw):undefined;
        if(message===undefined||(typeof message==='string'?Buffer.byteLength(message):message.byteLength)>this.#limits.maxBytes||
          !this.#waiting&&this.#queue.length>=this.maxQueued){
          this.#failed='WEBSOCKET_LIMIT';this.close();return;
        }
        if(this.#waiting)this.#waiting(null,message);else this.#queue.push(message);
      });
      return ()=>ws.removeEventListener('open',opened);
    },()=>this.close());}catch(e){this.close();throw e;}
  }
  send(message:WebSocketMessage):void{
    const s=this.#socket;
    if(!s||!this.#connected||this.#closed||s.readyState!==WebSocket.OPEN)throw Error('WEBSOCKET_STATE');
    const size=typeof message==='string'?Buffer.byteLength(message):message.byteLength;
    if(size>this.#limits.maxBytes||s.bufferedAmount+size>this.#limits.maxBytes)throw Error('WEBSOCKET_LIMIT');
    s.send(typeof message==='string'?message:Buffer.from(message));
  }
  async receive(signal?:AbortSignal):Promise<WebSocketMessage>{
    if(signal?.aborted)throw Error('NETWORK_CANCELLED');
    if(!this.#connected||this.#closed||this.#waiting)throw Error(this.#failed??'WEBSOCKET_STATE');
    const queued=this.#queue.shift();if(queued!==undefined)return queued;
    if(this.#peerEnded)throw Error(this.#failed??'WEBSOCKET_CLOSED');
    return operation<WebSocketMessage>(this.#limits.timeoutMs,signal,done=>{
      this.#waiting=done;return ()=>{this.#waiting=undefined;};
    },()=>{});
  }
  close():void{
    if(this.#closed)return;this.#closed=true;this.#queue.length=0;this.#waiting?.(Error(this.#failed??'WEBSOCKET_CLOSED'));
    try{this.#socket?.close();}catch{/* 原生客户端已经关闭 */}
  }
}

/** One local IPC request/response, each with a 4-byte big-endian byte count.
 * Trusted host chooses the Unix socket or Windows named pipe. No authentication,
 * retries, multiplexing, or implicit business-result verification.
 */
export class IpcElement{
  readonly #limits:NetworkLimits;
  constructor(l:NetworkLimits){this.#limits=limits(l);}
  async request(endpoint:string,payload:Uint8Array,signal?:AbortSignal):Promise<Uint8Array>{
    const local=process.platform==='win32'?endpoint.startsWith('\\\\.\\pipe\\'):endpoint.startsWith('/');
    if(!local||endpoint.includes('\0')||endpoint.length>1024)throw Error('IPC_ENDPOINT');
    if(payload.byteLength>this.#limits.maxBytes)throw Error('NETWORK_LIMIT');
    let socket:Socket|undefined;
    try{return await operation<Uint8Array>(this.#limits.timeoutMs,signal,done=>{
      const s=createConnection({path:endpoint});socket=s;
      const header=Buffer.alloc(4);let headerBytes=0,body:Buffer|undefined,received=0;
      const request=Buffer.alloc(4+payload.byteLength);request.writeUInt32BE(payload.byteLength);request.set(payload,4);
      s.on('error',()=>done(Error('IPC_FAILED')));
      s.once('close',()=>done(Error('IPC_CLOSED')));
      s.once('connect',()=>s.write(request,e=>{if(e)done(Error('IPC_SEND_FAILED'));}));
      s.on('data',(chunk:Buffer)=>{
        let offset=0;
        if(headerBytes<4){
          const n=Math.min(4-headerBytes,chunk.length);chunk.copy(header,headerBytes,0,n);headerBytes+=n;offset=n;
          if(headerBytes<4)return;
          const size=header.readUInt32BE(0);if(size>this.#limits.maxBytes){done(Error('IPC_RESPONSE_LIMIT'));return;}body=Buffer.alloc(size);
        }
        const n=chunk.length-offset;
        if(!body||n>body.length-received){done(Error('IPC_FRAME'));return;}
        chunk.copy(body,received,offset);received+=n;
        if(received===body.length)done(null,new Uint8Array(body));
      });
      return ()=>s.destroy();
    },()=>socket?.destroy());}finally{socket?.destroy();}
  }
}

/** Transport-only JSON adapter, structurally compatible with SDK WorkflowTransport.
 * The network package does not import SDK or define Workflow semantics.
 */
export function ipcWorkflowTransport(ipc:IpcElement,endpoint:string):(request:unknown,signal:AbortSignal)=>Promise<unknown>{
  return async(q,signal)=>JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(await ipc.request(endpoint,Buffer.from(JSON.stringify(q)),signal))) as unknown;
}
