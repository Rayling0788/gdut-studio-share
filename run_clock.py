"""Cross-check Windows NTP offsets and anchor the run to a monotonic clock."""

import asyncio
import re
import statistics
import subprocess
import time
from datetime import datetime, timedelta

SOURCES = ("ntp.aliyun.com", "ntp.tencent.com")


def sample(host):
    response = subprocess.run(
        [
            "w32tm.exe",
            "/stripchart",
            "/computer:" + host,
            "/dataonly",
            "/samples:3",
            "/period:1",
        ],
        capture_output=True,
        timeout=10,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    offsets = [
        float(x.replace(b",", b"."))
        for x in re.findall(rb"([+-]\d+[.,]\d+)s\s*$", response.stdout, re.M)
    ]
    if len(offsets) < 2 or max(offsets) - min(offsets) > 0.2:
        raise ValueError("unstable samples")
    return statistics.median(offsets)


class RunClock:
    def __init__(self, zone):
        self.zone = zone
        self.anchor = None

    def now(self):
        if self.anchor is None:
            return datetime.now(self.zone)
        epoch, tick = self.anchor
        return epoch + timedelta(seconds=time.monotonic() - tick)

    async def calibrate(self, report):
        wall, tick = time.time(), time.monotonic()
        results = await asyncio.gather(
            *(asyncio.to_thread(sample, host) for host in SOURCES),
            return_exceptions=True,
        )
        if any(isinstance(x, BaseException) for x in results):
            report("校时样本不足，沿用系统时间，请核对 Windows 时钟")
            return False
        a, b = results
        drift = abs((time.time() - wall) - (time.monotonic() - tick))
        if abs(a - b) > 0.2 or max(abs(a), abs(b)) > 5 or drift > 0.2:
            report("校时结果异常，沿用系统时间，请核对 Windows 时钟")
            return False
        offset = (a + b) / 2
        self.anchor = (
            datetime.now(self.zone) + timedelta(seconds=offset),
            time.monotonic(),
        )
        report(f"脚本校时完成，偏差修正 {offset:+.3f} 秒，Windows 时间未修改")
        return True
