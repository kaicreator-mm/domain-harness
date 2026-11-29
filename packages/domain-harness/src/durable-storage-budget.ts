import { lstatSync } from 'node:fs';
import { durableSQLiteGeometry } from './durable-contract.js';
import type { DurableStoreLimits } from './durable-contract.js';
import type { SQLiteDatabaseElement } from './standard-sqlite.js';

const natural=(n:number):boolean=>Number.isSafeInteger(n)&&n>=0;
export class DurableCapacityError extends Error {
  constructor() {super('DH_DURABLE_CAPACITY');}
}

/** 当前文件族实际字节；不读取未受信路径，不把符号链接/硬链接计为合法存储。 */
function family(path:string):Readonly<{bytes:number;files:number}> {
  let bytes=0,files=0;
  for (const name of [path,path+'-wal',path+'-shm',path+'-journal']) {
    try {
      const info=lstatSync(name);
      if (!info.isFile()||info.isSymbolicLink()||info.nlink!==1||!natural(info.size)) throw new DurableCapacityError();
      bytes+=info.size;files++;
      if (!natural(bytes)) throw new DurableCapacityError();
    } catch(error) {
      if (name===path||(error as NodeJS.ErrnoException|null)?.code!=='ENOENT') throw error;
    }
  }
  return {bytes,files};
}

/**
 * T01 固定短写入的保守预留：实际已占字节 + 全库页写入/检查点余量
 * + 本次新增载荷的页余量和固定结构余量。事务内先测量、提交前再测量。
 * 这不是 OS 配额或任意 SQLite 写放大的数学上限；不涵盖尚未实现的备份/暂存恢复。
 */
export function requireDurableCapacity(db:SQLiteDatabaseElement,path:string,limits:DurableStoreLimits,growth:number):void {
  if (!natural(growth)) throw new DurableCapacityError();
  const {pageSize,pageCount}=durableSQLiteGeometry(db);
  if (!natural(pageSize)||pageSize<512||pageSize>65536||!natural(pageCount)) throw new DurableCapacityError();
  const extraPages=Math.ceil(growth/pageSize)*4+64;
  const pages=pageCount+extraPages;
  // 用 BigInt 避免配置极值在估算时精度丢失。
  const capacity=BigInt(limits.maxPhysicalBytes);
  const live=BigInt(pages)*BigInt(pageSize);
  if (path===':memory:') {
    if (live>capacity) throw new DurableCapacityError();
    return;
  }
  const f=family(path);
  // WAL frame header 24 bytes，主库 checkpoint 与 WAL 同时占用空间；SHM 扩展另预留。
  const reserve=live+BigInt(pages)*BigInt(pageSize+24)+32768n;
  if (BigInt(f.bytes)+reserve>capacity || Math.max(f.files,3)>limits.maxManagedFiles) throw new DurableCapacityError();
}

/** 逻辑配额计数的是明确列载荷的 UTF-8/字节串表示，不是 SQLite 页或 JS 堆大小。 */
export function logicalBytes(values:readonly (string|number|Uint8Array|null)[]):number {
  let total=0;
  for (const value of values) {
    total+=value===null?0:typeof value==='object'?value.byteLength:Buffer.byteLength(String(value));
    if (!natural(total)) throw new DurableCapacityError();
  }
  return total;
}
