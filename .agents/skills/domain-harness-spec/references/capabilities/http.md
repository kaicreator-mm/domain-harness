# 可信 HTTP 调用

API: HttpElement HttpLimits HttpRequest HttpResponse

由宿主选择可信 URL；默认 HTTPS，显式 `allowTrustedHttp` 仅用于可信本地或私有测试端点，不是网络授权机制。有限请求和响应 UTF-8 字节及完整调用超时；GET/POST，返回实际状态和响应文本，不自动跟随重定向或重试。取消是本地传输结算，不代表远端效果撤销。领域协议、凭据、业务校验由 Business 或宿主负责。

[完整能力及成员目录](../capabilities.md)。
