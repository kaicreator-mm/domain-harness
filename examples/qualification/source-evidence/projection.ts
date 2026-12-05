import {SourceEvidenceElement} from '@kaicreator/dh-ext-evidence';
export type {ObservedValue} from '@kaicreator/dh-ext-evidence';
/** 原有两域业务报告类型与 schema 保持不变；公共记录器来自可选 Ext。 */
export class SourceEvidence extends SourceEvidenceElement<'catalog'|'workshop'>{}
