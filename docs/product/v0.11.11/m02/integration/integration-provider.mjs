let raw='';for await(const c of process.stdin)raw+=c;
const q=JSON.parse(raw);if(q.role!=='forge-build'||q.input.opportunity!=='growth')throw Error('TECHNICAL_SCOPE');
console.log(JSON.stringify({id:q.id,revision:q.revision,requestRef:q.requestRef,value:{id:'technical-counter',revision:'v2',rootContract:'integrated-technical/v1',sourceRef:q.sourceRef,content:{offset:2}}}));
