"""Public connectivity check only. Never reads the course account."""

import asyncio
import ctypes
import re
import subprocess
from threading import Thread
import time
import httpx

AUTH = "authserver.gdut.edu.cn"
SITES = {
    "教务系统": "https://jxfw.gdut.edu.cn/",
    "统一认证": f"https://{AUTH}/authserver/login",
}
SLOW_MS = 1500


def ping(host):
    try:
        p = subprocess.run(
            ["ping.exe", "-4", "-n", "2", "-w", "1000", host],
            capture_output=True,
            timeout=5,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        if b"198.18." in p.stdout or b"198.19." in p.stdout:
            return "虚拟地址，以 HTTPS 为准"
        samples = re.findall(rb"([=<]\d+)\s*ms\b.*TTL=", p.stdout, re.I)
        return (
            ", ".join(x.decode() + " ms" for x in samples)
            or "无可用回包，以 HTTPS 为准"
        )
    except Exception:
        return "不可用，以 HTTPS 为准"


async def https(url):
    try:
        async with httpx.AsyncClient(timeout=4, follow_redirects=False) as client:
            start = time.monotonic()
            r = await client.get(url)
            ms = round((time.monotonic() - start) * 1000)
            ok = r.status_code == 200 or (
                r.is_redirect
                and r.next_request is not None
                and r.next_request.url.scheme == "https"
                and r.next_request.url.host == AUTH
            )
            return ok and ms < SLOW_MS, f"HTTP {r.status_code}，{ms} ms"
    except Exception as exc:
        return False, "HTTPS " + type(exc).__name__


def alert(text):
    ctypes.windll.user32.MessageBoxW(None, text, "广工网络预检", 0x00040030)


async def precheck(report):
    report("开始网络预检，仅访问公开入口")
    warnings = []

    async def probe(label, url):
        try:
            icmp, (ok, details) = await asyncio.wait_for(
                asyncio.gather(
                    asyncio.to_thread(ping, httpx.URL(url).host), https(url)
                ),
                timeout=8,
            )
        except Exception as exc:
            icmp, ok, details = "未完成", False, type(exc).__name__
        report(f"{label} · Ping {icmp} · {details}")
        if not ok:
            warnings.append(f"{label}：{details}")

    await asyncio.gather(*(probe(label, url) for label, url in SITES.items()))
    if warnings:
        msg = "网络异常或偏慢，请及时检查网络及广工直连规则。脚本仍按计划运行。"
        report(msg)
        try:
            Thread(
                target=alert, args=("\n".join([msg, *warnings]),), daemon=True
            ).start()
        except RuntimeError:
            report("弹窗不可用，请查看日志")
    else:
        report("两个公开入口均可访问")
    return not warnings


if __name__ == "__main__":
    asyncio.run(precheck(print))
