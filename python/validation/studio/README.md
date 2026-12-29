# V02 · 离线 Studio 消费者

固定 TS 7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5。按 A01 的 build-ts-reference.sh 独立构建，随后从仓库根运行以下命令复核预录内容。不得以 Python 输出回填期望。

```sh
python python/validation/studio/record.py "$TS_BUILD" > studio-replay.json
cmp studio-replay.json python/validation/studio/reference.json
```

Python 验证端设置 DH_WHEEL 为 G01 的 wheel 路径，DH_WHEELHOUSE 为包含本机 PyYAML wheel 的目录。可选 DH_STUDIO_REPORT 指定本次双端明细输出文件。运行 `python -m pytest -q python/validation/studio`。测试会校验 SHA256，在临时环境离线安装，用隔离解释器运行复制出的应用。逐组检查 R6.md 领域约束、SDK 输出与模拟副作用，再逐字段对照预录 TS。

宿主只使用合成项目 P/Q、临时 SQLite、模拟时钟和内存适配器。R05 的派发和回执是内存计数。R06 使用两个真实进程竞争恢复。没有 GPU、训练、模型服务、部署或对 R6 仓库的操作。资格仅覆盖隔离消费场景，应用侧集成需另行验证。
