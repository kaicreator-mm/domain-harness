# Ext Workflow
- WorkflowEndpointElement(options).handle(request): trusted host authorization, pinned contract/revision/package, independent StandardWorkflowSession, correlated reply including actual child run/scope and outcome.
- ExternalWorkflowElement(identity,transport).invoke(root,input,current,verify): uses existing parent invokeOutcome budget, exact identity/correlation/currentness and Business result verification, uncertain transport returns UNKNOWN.
- ipcWorkflowTransport(ipc,endpoint), httpWorkflowTransport(http,url,headers): explicit IPC or HTTP request/reply transport.
- Same-process: use existing NativeWorkflowContext.child directly; shares root budget. Across-process and remote: independent child budget, no retry, distributed ledger, exactly-once, remote cancellation/effect or automatic authentication promise. Host authorizes endpoints, callers and effects. JSON <=64KiB plus transport limits.
