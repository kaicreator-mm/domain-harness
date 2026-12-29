# DomainHarness Python SDK 0.1.0

面向 CPython 3.12 和 3.13。以 TS SDK 0.11.11 为语义基准。应用从 `domain_harness` 导入公开 API。函数和方法使用 snake_case，数据字段沿用合同原名。核心安装只依赖 PyYAML 6.0.5。运行不需要 Node、Ext、UI、Evolution 或模型密钥。

## 离线安装

以下命令从本目录执行。先用交付清单核对 wheel 和 sdist 的 SHA256，将目标平台的 PyYAML wheel 放入 wheelhouse。使用全新虚拟环境，Windows 从 .venv/Scripts 激活，Linux 从 .venv/bin 激活。

```sh
python -m venv .venv
# 激活 .venv 后执行
python -m pip install --no-index --find-links wheelhouse --require-hashes -r examples/runtime.lock
python -m pip install --no-index --no-deps dist/domain_harness-0.1.0-py3-none-any.whl
python -m pip check
python -I examples/consumer.py
```

成功时输出 DOMAIN_HARNESS_CONSUMER_OK。示例用真实 YAML、JSON 和一次性会话处理合成输入。工作流状态和文件读取结果采用各自的判别字段。持久化由 ClientWorkflowStoreElement 签发句柄，宿主负责授权、时钟、进程连续性和业务数据库。CREATED 只确认登记。未知操作须按原标识回读，禁止盲目重投。

## 重建与回退

在独立构建环境安装 examples/build.lock 中的固定构建依赖，运行以下命令。wheelhouse 须包含锁中各项，锁文件记录 SHA256。重建包单独验证，保留原始交付工件和清单。

```sh
python -m pip install --no-index --find-links wheelhouse --require-hashes -r examples/build.lock
python -m pip wheel --no-index --no-build-isolation --no-deps --wheel-dir rebuilt dist/domain_harness-0.1.0.tar.gz
```

升级前停派新任务、关闭存储并备份旧环境锁、原工件、私有库和宿主连续性记录。验证失败时停止新进程，执行 `python -m pip uninstall -y domain-harness`，确认 `python -I -c "import domain_harness"` 因模块不存在而失败。重建旧环境，使用已核验的旧工件和配套备份，复核外部效果和授权后再恢复派发。首次安装可直接移除新环境。不要跨语言复制私有表。示例不会修改 R6，也不执行真实训练。

## 接口与验证

[API 索引](examples/API.md) 按声明列出 TypeScript 名、Python 名、源位置及访问方式。类型检查器通过 py.typed 识别公开名。对未公开的 UNDEFINED、ManagedRuntime 和未登记的模块成员，运行时和静态导入均应失败。

从仓库根目录运行 `python -m pytest -q python/tests/exports`，对照固定声明清单检查 206 个根名、公开成员、位置参数和工厂约束。负例删除实际方法，也检查继承的抽象方法不能冒充实现。应用侧在安装环境以 `python -m mypy --strict --follow-imports=silent examples/consumer.py` 检查示例。项目跟踪记录位于 [G01](https://github.com/kaicreator-mm/domain-harness/issues/1977)，最终安装矩阵以 [V03](https://github.com/kaicreator-mm/domain-harness/issues/1981) 为准。
