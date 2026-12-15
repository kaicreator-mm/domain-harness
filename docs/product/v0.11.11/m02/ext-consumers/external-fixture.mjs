let text='';for await(const c of process.stdin)text+=c;
const q=JSON.parse(text),mode=process.argv[2];
const value=q.role==='formal-tool'?{total:q.input.values.reduce((a,b)=>a+b,0)}:{fixture:true};
console.log(JSON.stringify({id:q.id,revision:mode==='foreign'?'wrong':q.revision,requestRef:q.requestRef,value}));
