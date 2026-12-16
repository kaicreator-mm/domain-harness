# Component Skills

先根据真实任务选择组件，只加载相关叶 Skill。签名/权限以实际安装版本为准；不可用组件应显式安装或选择替代。

| 组件 | 用途 | Skill |
| --- | --- | --- |
| IpcElement | 本地 Unix socket/Windows named pipe 的有界请求 | [读取](ipc-element/SKILL.md) |
| TcpElement | 有界可信 TCP 字节流 | [读取](tcp-element/SKILL.md) |
| UdpElement | 有界 IPv4 数据报 | [读取](udp-element/SKILL.md) |
| WebSocketElement | 可信 WS/WSS 有界客户端 | [读取](web-socket-element/SKILL.md) |
| ipcWorkflowTransport | 将 IPC 请求承载为结构化 WorkflowTransport | [读取](ipc-workflow-transport/SKILL.md) |
