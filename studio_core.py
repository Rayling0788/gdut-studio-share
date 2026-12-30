"""Local plan store and private, Windows-user-scoped account vault."""

import asyncio, json, msvcrt, os, sys, tempfile
from pathlib import Path
import gdut_run as g

BASE = Path(__file__).resolve().parent
DATA = Path(os.environ["LOCALAPPDATA"]) / "GDUTStudioShare"
CONSENT = DATA / "notice-v1.accepted"
MCP_ON = DATA / "mcp.enabled"


def require_mcp():
    if not CONSENT.is_file() or not MCP_ON.is_file():
        raise PermissionError("请在分享版的 AI 接入页开启本地 MCP")


PLAN = DATA / "plan.json"
VAULT = DATA / "account.dpapi"
DRAFT = DATA / "proposal.json"
LOCK = DATA / "task.lock"


def atomic(path, raw):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        f.write(raw)
    try:
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def save(path, obj):
    atomic(path, json.dumps(obj, ensure_ascii=False, indent=2).encode("utf8"))


def plan():
    if PLAN.exists():
        return clean(json.loads(PLAN.read_bytes()))
    cfg = json.loads((BASE / "electives.example.json").read_bytes())
    cfg.pop("username")
    cfg["start"] = (g.now() + g.timedelta(days=1)).strftime("%Y-%m-%d 12:00:00")
    return cfg


def clean(cfg):
    fields = (
        ("start", "target_count", "groups") if "groups" in cfg else ("start", "courses")
    )
    out = {k: cfg[k] for k in fields}
    groups = out["groups"] if "groups" in out else [out["courses"]]
    if not isinstance(groups, list) or not groups or len(groups) > 100:
        raise ValueError("请填写有效分组")
    for group in groups:
        if not isinstance(group, list) or not 1 <= len(group) <= 200:
            raise ValueError("每组需有 1 至 200 个教学班")
        for row in group:
            if (
                not isinstance(row, list)
                or len(row) != 3
                or not all(
                    isinstance(v, str)
                    and v.strip()
                    and len(v) <= 120
                    and v.isprintable()
                    for v in row[1:]
                )
            ):
                raise ValueError("请填写编号、教师、课程名称")
    g.configure(dict(out, username=""), preview=True)
    return out


def warnings(cfg):
    clean(cfg)
    issues = []
    if any(
        t.startswith("示例教师") or n.startswith("示例课程") for _, t, n in g.TARGETS
    ):
        issues.append("请替换示例课程")
    if g.now() >= g.FINAL + g.timedelta(minutes=1):
        issues.append("请更新开选时间")
    if not VAULT.exists():
        issues.append("请添加教务账号")
    return issues


def set_account(username, password):
    import win32crypt

    if not username.strip() or not password:
        raise ValueError("请填写学号和密码")
    raw = json.dumps(dict(username=username.strip(), password=password)).encode()
    atomic(VAULT, win32crypt.CryptProtectData(raw, "GDUT Studio", None, None, None, 1))


def account():
    import win32crypt

    return json.loads(
        win32crypt.CryptUnprotectData(VAULT.read_bytes(), None, None, None, 1)[1]
    )


def acquire():
    DATA.mkdir(parents=True, exist_ok=True)
    f = LOCK.open("a+b")
    try:
        msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        f.close()
        raise RuntimeError("已有任务在运行")
    return f


def busy():
    try:
        acquire().close()
    except RuntimeError:
        return True
    return False


def worker(live):
    with acquire():
        cfg = plan()
        errors = warnings(cfg)
        if errors:
            raise ValueError("，".join(errors))
        g.D = DATA
        g.configure(dict(cfg, username=account()["username"]))
        result = asyncio.run(
            g.main(
                live,
                account,
                lambda status: print("PHASE " + status, flush=True),
                guarded=True,
            )
        )
        g.say(result)
        return 0 if result.startswith(("选课成功：", "登录及课程核对通过")) else 2


def bridge():
    from mcp.server.fastmcp import FastMCP
    from pydantic import BaseModel, Field, ConfigDict

    class Course(BaseModel):
        model_config = ConfigDict(extra="forbid")
        task_id: int = Field(gt=0)
        teacher: str
        name: str

    server = FastMCP("GDUT Studio")

    @server.tool()
    def get_plan() -> dict:
        """Read local course priorities only. Rows are [teaching task ID, teacher, title]. No login."""
        require_mcp()
        return plan()

    @server.tool()
    def check_plan() -> dict:
        """Validate the saved plan offline. No requests to the school."""
        require_mcp()
        cfg = plan()
        return {
            "issues": warnings(cfg),
            "goal": g.GOAL,
            "classes": len(g.TARGETS),
            "timezone": "Asia/Shanghai",
        }

    @server.tool()
    def get_status() -> dict:
        """Read task activity and proposal status. Does not include credentials or logs."""
        require_mcp()
        return {
            "running": busy(),
            "proposal_pending": DRAFT.exists(),
            "saved": PLAN.exists(),
        }

    @server.tool()
    def propose_plan(start: str, target_count: int, groups: list[list[Course]]) -> dict:
        """Stage an elective draft only. Beijing time YYYY-MM-DD HH:MM:SS. Replaces the pending draft. User reviews and saves in the desktop app."""
        require_mcp()
        cfg = clean(
            dict(
                start=start,
                target_count=target_count,
                groups=[
                    [[c.task_id, c.teacher.strip(), c.name.strip()] for c in group]
                    for group in groups
                ],
            )
        )
        save(DRAFT, cfg)
        return {
            "saved_as_draft": True,
            "active_plan_changed": False,
            "issues": warnings(cfg),
        }

    # Keep ownership of the process streams in the frozen Windows host.
    from mcp.server.stdio import stdio_server
    import anyio

    async def serve():
        async with stdio_server(
            anyio.wrap_file(sys.stdin), anyio.wrap_file(sys.stdout)
        ) as (r, w):
            service = server._mcp_server
            await service.run(r, w, service.create_initialization_options())

    anyio.run(serve)


async def catalogue(client):
    rows = await client.get_courses(1000, 1)
    return [[r.id, r.teacher.strip(), r.name.strip(), r.chosen, r.limit] for r in rows]


async def fetch():
    client = g.SessionClient(g.Account.model_validate(account()))
    try:
        await client.login()
        client.pin()
        return await catalogue(client)
    finally:
        await client.release()
        client._portal.client.close()


async def smoke():
    import win32crypt
    from gdut_course_grabber.core.grabber import Grabber

    test = win32crypt.CryptProtectData(b"offline", "test", None, None, None, 1)
    assert win32crypt.CryptUnprotectData(test, None, None, None, 1)[1] == b"offline"

    def response(req):
        assert req.url.path.endswith("getDataList.action")
        return g.httpx.Response(
            200,
            json={
                "rows": [
                    dict(
                        kcrwdm=555,
                        kcmc="测试课",
                        teaxm="甲",
                        kcflmc="选修",
                        jxbrs=2,
                        pkrs=3,
                    )
                ]
            },
        )

    client = object.__new__(g.SessionClient)
    async with g.httpx.AsyncClient(
        base_url="https://offline.invalid", transport=g.httpx.MockTransport(response)
    ) as client.pinned:
        assert await catalogue(client) == [[555, "甲", "测试课", 2, 3]]
    print("PASS: DPAPI / GDUTMeow / offline catalogue")


if __name__ == "__main__":
    if sys.stdout:
        sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    if sys.stdin:
        sys.stdin.reconfigure(encoding="utf-8")
    if (
        sys.argv[1:] in (["--run"], ["--check"], ["--catalog"])
        and not CONSENT.is_file()
    ):
        sys.exit("请先打开分享版主程序并阅读使用说明")
    if sys.argv[1:] == ["--mcp"]:
        bridge()
    elif sys.argv[1:] == ["--self-test"]:
        asyncio.run(smoke())
    elif sys.argv[1:] == ["--catalog"]:
        try:
            with acquire():
                print("CATALOG " + json.dumps(asyncio.run(fetch())))
        except Exception as exc:
            print("读取课程失败，请检查登录和网络。", type(exc).__name__)
            sys.exit(1)
    elif sys.argv[1:] in (["--run"], ["--check"]):
        try:
            code = worker(sys.argv[1] == "--run")
        except (ValueError, RuntimeError) as e:
            print("未启动：", str(e))
            code = 1
        except Exception as e:
            print("任务异常，请核对账号和网络：", type(e).__name__)
            code = 1
        sys.exit(code)
    else:
        sys.exit("Use --mcp, --run or --check")
