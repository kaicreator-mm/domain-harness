// E68: combine append-only experience extension with exact base, never authorize dispatch.
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {validateRegistry} from './experience-registry.mjs';
export function loadExtendedRegistry(baseBytes,extension,contract){
 const bytes=Buffer.from(baseBytes);
 const blob=createHash('sha1').update('blob '+bytes.length+'\0').update(bytes).digest('hex');
 assert.equal(extension?.baseRegistryBlob,blob,'BASE_REGISTRY_PIN');
 const base=JSON.parse(bytes);
 validateRegistry(base,contract);validateRegistry(extension,contract);
 const combined={...base,status:extension.status,sourceHead:extension.sourceHead,entries:[...base.entries,...extension.entries]};
 validateRegistry(combined,contract);
 return combined;
}
