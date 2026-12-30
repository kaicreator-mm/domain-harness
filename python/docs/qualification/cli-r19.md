# R19 · Windows 批量 CLI 回收时序

第 1986 号台账第 210 行。TS 0.11.11 的 standard-cli.ts 在停止请求后给直接子进程 250 ms 退出宽限。超过时限仍不能确认退出时，调用方必须收到 CLI_REAP_TIMEOUT。SDK 不自动重新执行可能产生外部效果的命令。

## 如何复现

用新环境安装本目录 README 指定的 wheel 和锁定的运行依赖，进入离线包根目录。每组共用一个 CliElement，同时启动三个真实子进程。合并输出分别为 5、6、3 字节，限额 5 字节。期望依次是 abc、CLI_OUTPUT_LIMIT、abc。不修改原始 TS 记录、回放重试条件或 5000 ms 运行超时。

```sh
python -I python/examples/cli_batch.py --groups 30 --rounds 6 --limit 30
python -I python/examples/cli_batch.py --groups 30 --rounds 12 --limit 3
```

第一条用于测量机器饱和时的表现，每轮允许 90 个进程并发。第二条由宿主限制为 3 组、最多 9 个在途命令。超出组数的请求留在宿主队列，组内仍并发。脚本遇到任何不符都会输出实际结果及轮次、组号并返回非零状态。两组结果分别报告。

## 证据与根因

- [原记录](https://github.com/kaicreator-mm/domain-harness/pull/2009#issuecomment-8136924820) 只保留 Windows 3.13.12 一次失败的用例名，无法回溯确认那一次的具体错误码。
- [原始负载](https://github.com/kaicreator-mm/domain-harness/actions/runs/52711538770) 在 12 组并发下两个版本各 144 组通过。升至 30 组后，Windows 3.12 与 3.13 中间项分别有 61/180、83/180 次变成 CLI_REAP_TIMEOUT。
- [进程句柄跟踪](https://github.com/kaicreator-mm/domain-harness/actions/runs/52711751901) 中，3.13 的 PID 9836 在 525.06 ms 收到第 6 字节并进入 CLI_OUTPUT_LIMIT，525.08 ms 请求终止，775.95 ms 宽限到期。此时退出码已变成 1，但零等待返回 258（WAIT_TIMEOUT）。仅凭退出码缓存会过早确认回收。实际退出通知尚未就绪，不能把该结果改写成输出超限。该证据无法定位 Windows 内核中具体耗时的子系统。
- [仅限制启动](https://github.com/kaicreator-mm/domain-harness/actions/runs/52712150034) 至 1 个在途 spawn 仍分别出现 24 和 61 次超时。[按组限制整个生命周期](https://github.com/kaicreator-mm/domain-harness/actions/runs/52712390936) 后，两个版本在上限 6 组及 3 组下共 720 组全部通过。同次无约束对照分别有 73 和 71 次超时。缩小启动窗口无法限制同时等待退出确认的进程总数。
- 另两条确定性回归在旧代码均失败。已退出的直接子进程可能先释放 transport，再处理缓存中的超限输出，重复 kill 使 CLI_OUTPUT_LIMIT 被 CLI_CLEANUP_FAILED 覆盖。现对直接子进程复核 returncode，Linux 清组逻辑保留。POSIX 上 Popen.poll 可能先于 asyncio 消费退出状态，导致真实退出码 7 被报告为 255。现用 waitid(WNOWAIT) 非消费检查。Windows 用句柄零等待，缓存为 1 但句柄未就绪的反例仍超时。

## 修订版实测

以下按组计数，展示失败数与总组数。每组 3 个真实子进程。

| 安装版 | 每轮 30 组全部并发 | 宿主最多 3 组并发 |
|---|---:|---:|
| [Windows 3.12.10](https://github.com/kaicreator-mm/domain-harness/actions/runs/52713164324/job/163140317536) | 84/180 | 0/360 |
| [Windows 3.13.17](https://github.com/kaicreator-mm/domain-harness/actions/runs/52713164324/job/163140318349) | 38/180 | 0/360 |
| Linux 3.12.16 | 0/180 | 0/180 |
| Linux 3.13.5 | 0/180 | 0/180 |

Windows 无约束对照中，122 次偏差全部为中间项 CLI_REAP_TIMEOUT。该诊断步骤按非零退出记录，工作流允许继续执行有界验收。Windows 两台均通过原 concurrent 及三个时序检查，Linux 专用 pidfd 测试只在 Linux 运行。独立验收在 Linux 禁用终止操作，验证真实存活的进程仍会触发 CLI_REAP_TIMEOUT，再由验收代码清理。

## 额外的 TS 运行时对照

[Windows TS 诊断](https://github.com/kaicreator-mm/domain-harness/actions/runs/52713910238) 使用 Node 24 直接转换并执行 TS 0.11.11 的 standard-cli.ts，文件 SHA256 为 df0a2cfdda4f7f5d764eaca76b30540585f5b3ae4087bed8ceaa07e362800eae。两端使用相同的 Python 子命令，另起工位，时序不一一配对。这是额外压力实验，未改写冻结的 TS 参照。

| TS 调用的解释器 | 30 组并发的回收超时 / 清理失败 | 3 组并发的回收超时 / 清理失败 |
|---|---:|---:|
| Windows Python 3.12 | 25 / 17 | 0 / 8 |
| Windows Python 3.13 | 58 / 12 | 0 / 13 |

每格共 180 组。两项 TS 诊断均因有界运行仍有 CLI_CLEANUP_FAILED 而断言失败。回收超时在两端均可复现，清理失败则与 Python 修订版不同。保留 Python 已确认退出后不再次 kill 的处理，不模拟 TS 偶发清理失败。未更改 TS 源码，未声明两端在压力下错误分布一致。

## 宿主接入

由同一批次的所有派发任务共享信号量。每个请求的三个命令在名额内并发，全部结算后再释放。示例仅演示调度，业务侧仍需处理返回的异常和请求排队超时。

```python
import asyncio

async def dispatch(cli, batches, limit=3):
    if limit < 1:
        raise ValueError("limit must be positive")
    slots = asyncio.Semaphore(limit)

    async def one_group(commands):
        async with slots:
            return await asyncio.gather(
                *(cli.run(file, args) for file, args in commands),
                return_exceptions=True,
            )

    return await asyncio.gather(*(one_group(group) for group in batches))
```

3 组是本次机器上的保守示例值。跨批次派发时将 slots 提到同一事件循环内的长期宿主对象。其他程序造成的系统负载仍可能导致超时，不能将示例值视为平台容量保证。SDK 未增加全局队列，未修改 xModel-Ext R6。
