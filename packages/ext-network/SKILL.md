# ext-network
- Package: @kaicreator/dh-ext-network, Node >=22.12, static root ESM.
- TcpElement(limits): connect(host,port,signal?), send(bytes,signal?), receive(signal?), close(); one operation at a time; reads byte chunks, not messages.
- UdpElement(limits,maxQueued?): bind(port?,address?,signal?), send(bytes,address,port,signal?), receive(signal?), close(); IPv4, loopback default, bounded datagrams and queue, dropped counter.
- No implicit retries, remote receipt, authentication or message framing. Trusted host chooses addresses; close on TCP cancellation/timeout. No inbound TCP server helper.
- Example: connect to an explicitly authorized device; send bytes and read until the application frame is complete; always close in finally.
- Actual representative tests: scripts/tests/ext-expansion.test.mjs in source repository.
- WebSocketElement(limits,maxQueued?): connect(ws/wss URL,signal?), send(text/bytes), receive(signal?), close(). Native client, bounded application queue and outbound bufferedAmount. Inbound bound checked after native message decoding; trusted endpoint only, not hard decoder memory limit. No automatic reconnect or remote receipt claim.

- IpcElement(limits).request(endpoint,payload,signal?): one length-prefixed binary request/response over trusted Unix socket or Windows named pipe, 4-byte big-endian byte count, bounded reply/time and explicit cancellation. No server framework, retry, multiplex or authentication.

Normal peer completion: TCP returns null after the final bytes (including later reads); WebSocket clean code 1000 drains already received messages, then rejects with WEBSOCKET_CLOSED. Explicit local close discards the queue; failures/limits remain failures.

- ipcWorkflowTransport(ipc,endpoint): JSON request/reply adapter over IpcElement, compatible with SDK WorkflowTransport by structural typing; no SDK dependency or Workflow interpretation.
