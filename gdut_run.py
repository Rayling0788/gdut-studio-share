import asyncio
import json
import logging
import time
import msvcrt
import os
import sys
from collections import deque
from datetime import datetime, timedelta, timezone
from pathlib import Path

D = Path(__file__).resolve().parent
sys.path[:0] = [str(D / "vendor"), str(D / "upstream/src")]
import httpx
from gdut_course_grabber.models import Account
from gdut_course_grabber.utils.eas import (
    AlreadySelected,
    AuthorizationFailed,
    CourseConflict,
    CourseIsFull,
    EasClient,
    NotSelectionTime,
    RequirementExceeded,
    VerifyNeeded,
)

logging.disable(logging.CRITICAL)
ZONE = timezone(timedelta(hours=8))


GROUPS = []
GOAL = 1


def configure(settings, *, preview=False):
    global START, END, PRE, FINAL, TARGETS, USERNAME, GROUPS, GOAL
    START = datetime.strptime(settings["start"], "%Y-%m-%d %H:%M:%S").replace(
        tzinfo=ZONE
    )
    PRE = START - timedelta(minutes=10)
    FINAL = START - timedelta(minutes=5)
    END = START + timedelta(minutes=5)
    USERNAME = settings["username"].strip()
    if "groups" in settings:
        if "courses" in settings:
            raise ValueError("分组选修与体育课不能混用")
        GROUPS = settings["groups"]
        if (
            not isinstance(GROUPS, list)
            or not GROUPS
            or any(not isinstance(x, list) or not x for x in GROUPS)
        ):
            raise ValueError("每组至少填写一门课程")
        TARGETS = [row for group in GROUPS for row in group]
        GOAL = settings["target_count"]
        if type(GOAL) != int or not 1 <= GOAL <= len(
            {row[2].strip() for row in TARGETS}
        ):
            raise ValueError("目标门数须在可选的不同课程数量范围内")
    else:
        GROUPS = []
        GOAL = 1
        TARGETS = settings["courses"]
    if not USERNAME and not preview:
        raise ValueError("请在 settings.local.json 中填写本地账号")
    if not TARGETS or len({x[0] for x in TARGETS}) != len(TARGETS):
        raise ValueError("请填写课程，教学任务编号不能重复")
    for n, teacher, sport in TARGETS:
        if type(n) != int or n <= 0 or not teacher.strip() or not sport.strip():
            raise ValueError("请核对课程配置")


from run_clock import RunClock

clock_source = RunClock(ZONE)


def now():
    return clock_source.now()


def say(s):
    msg = now().strftime("%m-%d %H:%M:%S ") + s
    print(msg, flush=True)
    with (D / "选课记录.txt").open("a", encoding="utf8") as f:
        f.write(msg + "\n")


def match(rows):
    result = []
    for num, teacher, sport in TARGETS:
        found = [c for c in rows if c.id == num]
        # Imported sports retain the exact catalogue name. Older plans store just the sport.
        names = (sport.strip(),)
        if not GROUPS and not sport.startswith(("体育", "大学体育", "公共体育")):
            names = ("体育(4)", f"体育(4)[周四89，{sport}]")
        if (
            len(found) != 1
            or found[0].teacher.strip() != teacher
            or found[0].name.strip() not in names
        ):
            raise ValueError(f"请核对课程 {num} 的名称和教师")
        result.append((found[0], sport))
    return result


ROTATE = object()


class SubmissionLimit:
    """One budget for an entire run, including all groups and full classes."""

    def __init__(self):
        self.count = 0
        self.next_at = None

    async def before(self):
        if self.count >= 30:
            return False
        if self.next_at is not None:
            delay = self.next_at - time.monotonic()
            if delay > 0:
                await asyncio.sleep(delay)
        self.count += 1
        return True


async def select(client, ordered, marker, clock, *, guarded=False):
    limit = SubmissionLimit() if guarded else None
    if not GROUPS:
        return await try_courses(client, ordered, marker, clock, limit)
    winners = {}
    by_id = {c.id: (c, title.strip()) for c, title in ordered}
    # Retain a separate run record even when the next attempt clears its own marker.
    attempt = marker.with_suffix(".pending")
    if marker.exists() or attempt.exists():
        return "已有提交记录，请核对课表，不重复提交"
    for rank, group in enumerate(GROUPS, 1):
        say(f"第 {rank} 组，已选 {len(winners)}/{GOAL}")
        pending = deque(group)
        while pending:
            entry = pending.popleft()
            number, teacher, _ = entry
            c, title = by_id[number]
            if title in winners:
                continue
            result = await try_courses(client, [(c, title)], attempt, clock, limit)
            if result is ROTATE:
                pending.append(entry)
                continue
            if result is None:
                continue
            if result.startswith("选课成功："):
                winners[title] = f"{title}（{teacher}）"
                with marker.open("a", encoding="utf8") as file:
                    file.write(f"已确认 {number} {title} {teacher}\n")
                attempt.unlink()
                say(f"已确认 {len(winners)}/{GOAL}：{title} {teacher}")
                if len(winners) == GOAL:
                    return "选课成功：" + "、".join(winners.values())
            else:
                return f"已确认 {len(winners)}/{GOAL} 门（{'、'.join(winners) or '无'}）。{result}"
    return f"候选课程已用完，已确认 {len(winners)}/{GOAL} 门（{'、'.join(winners) or '无'}）"


async def try_courses(client, ordered, marker, clock, limit=None):
    for c, sport in ordered:
        while True:
            if not START <= clock() < END:
                return "停止：不在选课时间内"
            if limit:
                if not await limit.before():
                    return "已达到单次任务 30 次提交上限，停止并核对课表"
                if not START <= clock() < END:
                    return "停止：不在选课时间内"
            with marker.open("x", encoding="utf8") as f:
                f.write(sport + " " + str(c.id))
            say("尝试 " + sport + " " + c.teacher)
            try:
                try:
                    await client.select_course(c)
                finally:
                    if limit:
                        limit.next_at = time.monotonic() + 1.0
            except CourseIsFull:
                marker.unlink()
                say(sport + " 已满")
                break
            except CourseConflict:
                if not GROUPS:
                    return "明确拒绝或需要验证，停止：CourseConflict"
                marker.unlink()
                say(sport + " 上课时间冲突，尝试下一门")
                break
            except NotSelectionTime:
                marker.unlink()
                delay = 1 if limit else 0.3
                say(f"系统提示尚未开放，{delay} 秒后重试")
                await asyncio.sleep(delay)
                if GROUPS:
                    return ROTATE
            except AlreadySelected:
                return "系统提示已经选过，停止"
            except (
                AuthorizationFailed,
                RequirementExceeded,
                VerifyNeeded,
            ) as e:
                return "明确拒绝或需要验证，停止：" + type(e).__name__
            except Exception as e:
                if limit:
                    if (
                        isinstance(e, httpx.HTTPStatusError)
                        and e.response.status_code == 429
                    ):
                        return "教务系统限制请求频率，已停止。请稍后核对课表，不要重复启动。"
                    return f"提交结果未确认（{type(e).__name__}），已停止。请先核对教务课表，勿重复提交。"
                delay = 0.3
                if isinstance(e, httpx.HTTPStatusError):
                    response = e.response
                    if response.is_redirect or response.status_code in (401, 403):
                        return f"登录或访问受限，停止：HTTP {response.status_code}"
                    if response.status_code == 429:
                        delay = 5
                    retry_after = response.headers.get("Retry-After")
                    if retry_after:
                        try:
                            seconds = int(retry_after)
                        except ValueError:
                            from email.utils import parsedate_to_datetime

                            try:
                                seconds = (
                                    parsedate_to_datetime(retry_after) - clock()
                                ).total_seconds()
                            except (ValueError, TypeError, OverflowError):
                                seconds = 5
                        delay = max(delay, seconds)
                remaining = (END - clock()).total_seconds()
                if delay >= remaining:
                    return "重试将超出截止时间，停止并核对课表"
                say(f"{sport} 提交异常 {type(e).__name__}，{delay} 秒后继续尝试")
                await asyncio.sleep(delay)
                marker.unlink()
                if GROUPS:
                    return ROTATE
            else:
                return "选课成功：" + sport + " " + c.teacher
    return None if GROUPS else "全部志愿已满"


async def wait_until(t):
    while (left := (t - now()).total_seconds()) > 0:
        await asyncio.sleep(min(15, left))


def session_event(response):
    if response.url.host == "jxfw.gdut.edu.cn" and "JSESSIONID" in response.cookies:
        say("教务服务器下发 JSESSIONID，等待课程查询验证")


class SessionClient(EasClient):
    pinned = None

    @property
    def client(self):
        return self.pinned if self.pinned is not None else super().client

    async def login(self):
        if self.pinned is None:
            await super().login()

    def pin(self):
        self.pinned = super().client
        self.pinned.follow_redirects = False

    async def release(self):
        if self.pinned is not None:
            await self.pinned.aclose()
            self.pinned = None


async def main(live, account_provider=None, phase=lambda value: None, *, guarded=False):
    mark = D / START.strftime("%Y%m%d_%H%M%S_提交保护.txt")
    if live:
        if now() >= END:
            return "选课时段已结束"
        if mark.exists() or mark.with_suffix(".pending").exists():
            return "已有提交记录，请核对课表，不重复提交"
        say(
            f"已就绪。北京时间 {FINAL:%Y-%m-%d %H:%M:%S} 登录，{START:%H:%M:%S} 开始。请保持电脑唤醒。"
        )
        phase("等待预检")
        await wait_until(PRE)
        if (FINAL - now()).total_seconds() > 25:
            from network_check import precheck

            phase("网络预检")
            await precheck(say)
        else:
            say("距离登录过近，跳过网络预检")
        if now() < FINAL:
            phase("等待校时")
            await wait_until(FINAL - timedelta(minutes=1))
            if (FINAL - now()).total_seconds() > 12:
                phase("正在校时")
                await clock_source.calibrate(say)
            else:
                say("距离验活过近，沿用系统时间")
        phase("等待验活")
        await wait_until(FINAL)
    else:
        say("只读检查，不会提交")
    if live:
        phase("登录验活")
    if account_provider is not None:
        accounts = [account_provider()]
    else:
        data = Path(os.environ["LOCALAPPDATA"]) / "GDUTMeow/GDUTCourseGrabber/v3"
        accounts = json.loads((data / "account.json").read_bytes())
    if len(accounts) != 1 or accounts[0]["username"] != USERNAME:
        return "请核对助手账号"
    client = SessionClient(Account.model_validate(accounts[0]))
    client._portal.client.event_hooks["response"].append(session_event)
    say("已新建独立会话，未加载历史 Cookie")

    async def catalog():
        ordered = match(await client.get_courses(1000, 1))
        say("会话验证通过：已读取并核对全部教学班")
        for c, s in ordered:
            say(f"{s} {c.teacher} {c.id} 已选 {c.chosen}/{c.limit}")
        return ordered

    if not live:
        await catalog()
        return "登录及课程核对通过，未提交"
    if now() >= FINAL + timedelta(minutes=1):
        return "已错过预定验证窗口，不重新登录"
    from gduter.exception import AccountNotActivatedError, InvalidCredentialsError

    try:
        for attempt, delay in enumerate((10, 15, 0), 1):
            if now() >= START:
                return "已到开选时间，验活未完成，停止"
            reset = False
            try:
                if client.pinned is None:
                    await client.login()
                    client.pin()
                if not any(
                    c.name == "JSESSIONID"
                    and c.value
                    and not c.is_expired()
                    and c.domain.lstrip(".") in ("gdut.edu.cn", "jxfw.gdut.edu.cn")
                    for c in client.client.cookies.jar
                ):
                    raise AuthorizationFailed()
                ordered = await catalog()
                break
            except (
                InvalidCredentialsError,
                AccountNotActivatedError,
                VerifyNeeded,
            ) as exc:
                return "登录被拒绝或需要本人验证，停止：" + type(exc).__name__
            except Exception as exc:
                reason = type(exc).__name__
                reset = client.pinned is None or isinstance(
                    exc, (AuthorizationFailed, json.JSONDecodeError)
                )
                if isinstance(exc, httpx.HTTPStatusError):
                    code = exc.response.status_code
                    reason = "HTTP " + str(code)
                    if (
                        code in (403, 429)
                        or "verify" in exc.response.headers.get("location", "").lower()
                    ):
                        return "访问受限或需验证，停止：" + reason
                    reset = reset or code == 401 or exc.response.is_redirect
                say(f"第 {attempt} 次验活失败：{reason}")
                if not delay:
                    return "连续三次验活失败，未提交选课：" + reason
                if now() + timedelta(seconds=delay) >= START:
                    return "无足够时间再次验活，停止"
            if reset:
                await client.release()
                client._portal.client.close()
                client = SessionClient(Account.model_validate(accounts[0]))
                client._portal.client.event_hooks["response"].append(session_event)
            say(f"{delay} 秒后重试验活")
            await asyncio.sleep(delay)
        say("最终验证通过。沿用当前会话，到点直接选课，不再检查或登录")
        phase("等待开选")
        await wait_until(START)
        phase("正在选课")
        return await select(client, ordered, mark, now, guarded=guarded)
    finally:
        await client.release()


def finish(result, live):
    say(result)
    if live and not result.startswith("选课成功："):
        import ctypes

        ctypes.windll.user32.MessageBoxW(
            None,
            result + "\n请查看脚本文件夹中的选课记录，并核对教务系统。",
            "广工选课 · 需确认",
            0x00040030,
        )


if __name__ == "__main__":
    if sys.argv[1:] not in (["--run"], ["--check"], ["--plan"]):
        sys.exit("请选择 --plan（离线）、--check（联网只读）或 --run（正式选课）")
    config = D / "settings.local.json"
    if not config.exists():
        sys.exit("请复制 settings.example.json 为 settings.local.json 并编辑")
    preview = sys.argv[1:] == ["--plan"]
    try:
        configure(json.loads(config.read_text(encoding="utf-8-sig")), preview=preview)
    except ValueError as exc:
        sys.exit(f"配置有误：{exc}")
    if preview:
        print("仅离线预览，未登录、未提交")
        if not USERNAME:
            print("尚未填写账号，正式运行前请核对账号和课程信息")
        if now() >= END:
            print("配置的选课时段已过，请更新日期和教学任务编号")
        print(
            "北京时间",
            START,
            "校时",
            FINAL - timedelta(minutes=1),
            "登录",
            FINAL,
            "截止",
            END,
        )
        print("目标门数", GOAL)
        for rank, group in enumerate(GROUPS or [TARGETS], 1):
            print(f"第 {rank} 组", " → ".join(x[2] for x in group))
        sys.exit(0)
    live = sys.argv[1:] == ["--run"]
    try:
        lock = (D / "run.lock").open("a+b")
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            sys.exit("已有实例运行，请勿重复打开")
        result = asyncio.run(main(live))
    except KeyboardInterrupt:
        result = "已取消本次运行"
    except Exception as e:
        result = "已停止，请检查登录、网络和课程：" + type(e).__name__
    finish(result, live)
