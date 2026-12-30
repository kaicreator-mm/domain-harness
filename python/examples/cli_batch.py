"""R19 stress. Run with an installed SDK. Each request starts three concurrent children."""

import argparse
import asyncio
import json
import sys
import time
from pathlib import Path

import domain_harness.cli as sdk

CHILD = (
    'import sys;sys.stdout.buffer.write(sys.argv[1].encode("utf-8"));'
    'sys.stderr.buffer.write(sys.argv[2].encode("utf-8"));'
    "sys.stdout.buffer.flush();sys.stderr.buffer.flush();sys.exit(int(sys.argv[3]))"
)


async def run_group(slots):
    # 在宿主侧限制同时执行的组数。每组仍由同一个 CLI 实例并发启动三个命令。
    async with slots:
        cli = sdk.CliElement(timeout_ms=5000, max_output_bytes=5)
        exe = getattr(sys, "_base_executable", None) or sys.executable
        return await asyncio.gather(
            *(
                cli.run(exe, ["-B", "-c", CHILD, "abc", err, "0"])
                for err in ("xy", "xyz", "")
            ),
            return_exceptions=True,
        )


async def main(rounds, groups, limit):
    slots = asyncio.Semaphore(limit)
    errors = 0
    start = time.perf_counter()
    for wave in range(rounds):
        batch = await asyncio.gather(*(run_group(slots) for _ in range(groups)))
        for index, result in enumerate(batch):
            error = result[1]
            if not (
                result[0] == result[2] == "abc"
                and isinstance(error, sdk.CliError)
                and str(error) == "CLI_OUTPUT_LIMIT"
            ):
                errors += 1
                print(
                    json.dumps(
                        {"wave": wave, "index": index, "actual": result}, default=str
                    )
                )
    print(
        json.dumps(
            {
                "platform": sys.platform,
                "python": sys.version.split()[0],
                "sdk": str(Path(sdk.__file__).resolve()),
                "groups": groups,
                "limit": limit,
                "completed": groups * rounds,
                "rounds": rounds,
                "failures": errors,
                "seconds": round(time.perf_counter() - start, 3),
            }
        )
    )
    return int(bool(errors))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--groups", type=int, default=30)
    parser.add_argument("--rounds", type=int, default=6)
    parser.add_argument("--limit", type=int, default=3)
    args = parser.parse_args()
    if min(args.rounds, args.groups, args.limit) < 1:
        parser.error("rounds, groups and limit must be positive")
    sys.exit(asyncio.run(main(args.rounds, args.groups, args.limit)))
