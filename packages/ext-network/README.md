# @kaicreator/dh-ext-network

Bounded native TCP and UDP transport elements. Optional package, independent of Kernel and no runtime registry. Install with the explicit direct dependencies declared in package.json. See [SKILL](./SKILL.md) for interfaces, usage and boundaries. Source repository tests execute real representative uses.

- TcpElement(limits): connect(host,port,signal?), send(bytes,signal?), receive(signal?), close(); one operation at a time; reads byte chunks, not messages.
- UdpElement(limits,maxQueued?): bind(port?,address?,signal?), send(bytes,address,port,signal?), receive(signal?), close(); IPv4, loopback default, bounded datagrams and queue, dropped counter.
- No implicit retries, remote receipt, authentication or message framing. Trusted host chooses addresses; close on TCP cancellation/timeout. No inbound TCP server helper.
- Example: connect to an explicitly authorized device; send bytes and read until the application frame is complete; always close in finally.

WebSocketElement: native Node client with separate text/binary message handling, bounded application queue and send buffer, explicit close/cancel. Native decoder allocates before message delivery; do not treat it as an untrusted-peer memory sandbox. No reconnect or server helper.

- IpcElement(limits).request(endpoint,payload,signal?): one length-prefixed binary request/response over trusted Unix socket or Windows named pipe, 4-byte big-endian byte count, bounded reply/time and explicit cancellation. No server framework, retry, multiplex or authentication.

Normal peer completion: TCP returns null after the final bytes (including later reads); WebSocket clean code 1000 drains already received messages, then rejects with WEBSOCKET_CLOSED. Explicit local close discards the queue; failures/limits remain failures.

- ipcWorkflowTransport(ipc,endpoint): JSON request/reply adapter over IpcElement, compatible with SDK WorkflowTransport by structural typing; no SDK dependency or Workflow interpretation.
