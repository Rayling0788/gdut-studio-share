"""Run without logging in or contacting the school or the clock servers."""

import asyncio
import json
import os
import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from urllib.parse import parse_qs

import gdut_run as g
import network_check
import run_clock


class TestLauncher(unittest.IsolatedAsyncioTestCase):
    def electives(self):
        settings = json.loads(
            Path(__file__).with_name("electives.example.json").read_text("utf8")
        )
        settings["username"] = "offline"
        self.addCleanup(
            g.configure,
            {
                "start": settings["start"],
                "username": "offline",
                "courses": settings["groups"][0],
            },
        )
        return settings

    def test_preview(self):
        cfg = self.electives()
        cfg["username"] = ""
        g.configure(cfg, preview=True)
        self.assertEqual((g.GOAL, list(map(len, g.GROUPS))), (2, [3, 2, 1]))
        with self.assertRaisesRegex(ValueError, "账号"):
            g.configure(cfg)
        cfg["groups"][1][0][0] = 101
        with self.assertRaisesRegex(ValueError, "重复"):
            g.configure(cfg, preview=True)

    async def test_grouped(self):
        settings = self.electives()
        for outcomes, expected, won in [
            ("nrfss", [101, 102, 103, 101, 102], 2),
            ("nsnffs", [101, 102, 103, 101, 103, 201], 2),
            ("nnnss", [101, 102, 103, 101, 102], 2),
            ("ss", [101, 102], 2),
            ("sfs", [101, 102, 103], 2),
            ("sffs", [101, 102, 103, 201], 2),
            ("fffss", [101, 102, 103, 201, 202], 2),
            ("fffscs", [101, 102, 103, 201, 202, 301], 2),
            ("sfffff", [101, 102, 103, 201, 202, 301], 1),
            ("ffffff", [101, 102, 103, 201, 202, 301], 0),
            ("sa", [101, 102], 1),
            ("same", [101, 103], 2),
        ]:
            cfg = json.loads(json.dumps(settings))
            if outcomes == "same":
                cfg["groups"][0][1][2] = cfg["groups"][0][0][2]
            g.configure(cfg)
            rows = [
                SimpleNamespace(id=i, teacher=t, name=n)
                for i, t, n in reversed(g.TARGETS)
            ]
            seen = []

            def clock(seen=seen, expected=expected):
                # A regression must fail the test instead of retrying forever.
                self.assertLess(len(seen), len(expected))
                return g.START

            async def send(course, seen=seen, outcomes=outcomes):
                seen.append(course.id)
                state = "s" if outcomes == "same" else outcomes[len(seen) - 1]
                if state == "n":
                    raise g.NotSelectionTime("early")
                if state == "r":
                    raise TimeoutError()
                if state == "f":
                    raise g.CourseIsFull("full")
                if state == "c":
                    raise g.CourseConflict("conflict")
                if state == "a":
                    raise g.AlreadySelected("already")

            with (
                patch.object(asyncio, "sleep"),
                tempfile.TemporaryDirectory() as tmp,
                patch.object(g, "say", lambda _: None),
            ):
                marker = Path(tmp) / "marker.txt"
                args = (
                    SimpleNamespace(select_course=send),
                    g.match(rows),
                    marker,
                    clock,
                )
                result = await g.select(*args)
                self.assertEqual(seen, expected)
                self.assertEqual(result.startswith("选课成功"), won == 2)
                self.assertEqual(
                    len(marker.read_text("utf8").splitlines())
                    if marker.exists()
                    else 0,
                    won,
                )
                if won:
                    self.assertIn("不重复提交", await g.select(*args))
                    self.assertEqual(seen, expected)
            with self.assertRaises(ValueError):
                g.match(rows[1:])
        settings["groups"][1][0][0] = 101
        with self.assertRaises(ValueError):
            g.configure(settings)

    async def test_lost_receipt(self):
        """The configured policy counts confirmed receipts, not server-side writes."""
        g.configure(self.electives())
        accepted = []

        def reply(request):
            if request.url.path.endswith("getDataList.action"):
                rows = [
                    {
                        "kcrwdm": i,
                        "kcmc": s,
                        "teaxm": t,
                        "kcflmc": "公选",
                        "jxbrs": 0,
                        "pkrs": 48,
                    }
                    for i, t, s in reversed(g.TARGETS)
                ]
                return g.httpx.Response(200, json={"rows": rows})
            number = int(parse_qs(request.content)[b"kcrwdm"][0])
            accepted.append(number)
            if len(accepted) == 1:
                raise g.httpx.ReadTimeout("lost receipt", request=request)
            return g.httpx.Response(200, text="1")

        # Exercise the upstream catalogue and selection parsers with no real session.
        client = object.__new__(g.SessionClient)
        async with g.httpx.AsyncClient(
            base_url="https://offline.invalid", transport=g.httpx.MockTransport(reply)
        ) as client.pinned:
            ordered = g.match(await client.get_courses(1000, 1))
            with (
                tempfile.TemporaryDirectory() as tmp,
                patch.object(g, "say"),
                patch.object(asyncio, "sleep") as sleep,
            ):
                marker = Path(tmp) / "marker.txt"

                def clock():
                    return g.END if sleep.await_count > 1 else g.START

                result = await g.select(client, ordered, marker, clock)
                sleep.assert_awaited_once_with(0.3)
                self.assertEqual(accepted, [101, 102, 103])
                self.assertTrue(result.startswith("选课成功"))
                records = marker.read_text("utf8").splitlines()
                self.assertEqual([row.split()[1] for row in records], ["102", "103"])
                self.assertIn(
                    "不重复提交", await g.select(client, ordered, marker, clock)
                )

    async def test_group_stop_conditions(self):
        g.configure(self.electives())
        ordered = g.match(
            [SimpleNamespace(id=i, teacher=t, name=s) for i, t, s in g.TARGETS]
        )
        for error, reason in [
            (g.NotSelectionTime("early"), "不在选课时间"),
            (g.AuthorizationFailed(), "AuthorizationFailed"),
            (g.VerifyNeeded(), "VerifyNeeded"),
            (g.RequirementExceeded("limit"), "RequirementExceeded"),
        ]:
            submit = AsyncMock(side_effect=error)
            with (
                self.subTest(error=type(error).__name__),
                tempfile.TemporaryDirectory() as tmp,
                patch.object(g, "say"),
                patch.object(asyncio, "sleep"),
            ):
                marker = Path(tmp) / "marker.txt"
                args = (SimpleNamespace(select_course=submit), ordered, marker)
                for outside in (g.START - timedelta(microseconds=1), g.END):
                    self.assertIn(
                        "不在选课时间",
                        await g.select(*args, Mock(return_value=outside)),
                    )
                submit.assert_not_awaited()
                clock = Mock(side_effect=[g.END - timedelta(milliseconds=10), g.END])
                result = await g.select(*args, clock)
                self.assertIn(reason, result)
                submit.assert_awaited_once_with(ordered[0][0])

    async def test_network(self):
        for healthy in (True, False):
            with (
                patch.object(network_check, "ping", return_value="mock"),
                patch.object(
                    network_check, "https", return_value=(healthy, "mock")
                ) as get,
                patch.object(network_check, "Thread") as popup,
            ):
                self.assertEqual(await network_check.precheck(lambda s: None), healthy)
                self.assertEqual(get.await_count, 2)
                self.assertEqual(popup.called, not healthy)

    async def test_retry_delays(self):
        g.START = datetime.now(UTC)
        g.END = g.START + timedelta(minutes=5)
        course = SimpleNamespace(id=101, teacher="示例")
        delays = []

        async def wait(sec):
            delays.append(sec)

        response = g.httpx.Response(
            429,
            headers={"Retry-After": "8"},
            request=g.httpx.Request("POST", "https://example.invalid"),
        )
        errors = [
            g.NotSelectionTime("mock"),
            TimeoutError(),
            g.httpx.HTTPStatusError(
                "mock", request=response.request, response=response
            ),
        ]

        async def send(c):
            if errors:
                raise errors.pop(0)

        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(g, "say", lambda _: None),
            patch.object(asyncio, "sleep", wait),
        ):
            result = await g.select(
                SimpleNamespace(select_course=send),
                [(course, "示例")],
                Path(tmp) / "lock",
                lambda: g.START,
            )
            self.assertTrue(result.startswith("选课成功"))
            self.assertEqual(delays, [0.3, 0.3, 8])

    async def test_time(self):
        for values, ok in [
            ([1.4, 1.42], True),
            ([-1, -1.1], True),
            ([1, 2], False),
            ([6, 6], False),
            ([OSError(), 1], False),
        ]:
            c = run_clock.RunClock(UTC)
            with patch.object(run_clock, "sample", side_effect=values):
                self.assertEqual(await c.calibrate(lambda _: None), ok)
                self.assertEqual(c.anchor is not None, ok)
                if ok:
                    self.assertAlmostEqual(
                        (c.now() - datetime.now(UTC)).total_seconds(),
                        sum(values) / 2,
                        delta=0.1,
                    )

    def test_samples(self):
        for sign in (b"+", b"-"):
            data = (b"11:20:02, " + sign + b"01.400002s\r\n") * 3
            with patch("subprocess.run", return_value=SimpleNamespace(stdout=data)):
                self.assertAlmostEqual(
                    run_clock.sample("example.invalid"), float(sign + b"1.400002")
                )

    async def test_timeline(self):
        settings = json.loads(
            Path(__file__).with_name("settings.example.json").read_text(encoding="utf8")
        )
        settings["username"] = "offline"
        g.configure(settings)

        async def run_case(full):
            t = [g.PRE]
            events = []

            async def wait(sec):
                t[0] += timedelta(seconds=sec)

            async def net(report):
                self.assertEqual(t[0], g.PRE)
                return True

            async def sync(report):
                events.append(("clock", t[0]))

            class Fake:
                def __init__(self, account):
                    self.pinned = None
                    self._portal = SimpleNamespace(
                        client=SimpleNamespace(event_hooks={"response": []})
                    )

                async def login(self):
                    events.append(("login", t[0]))

                def pin(self):
                    self.pinned = True
                    self.client = SimpleNamespace(
                        cookies=SimpleNamespace(
                            jar=[
                                SimpleNamespace(
                                    name="JSESSIONID",
                                    domain="jxfw.gdut.edu.cn",
                                    value="offline",
                                    is_expired=lambda: False,
                                )
                            ]
                        )
                    )

                async def get_courses(self, *args):
                    events.append(("read", t[0]))
                    return [
                        SimpleNamespace(
                            id=i, teacher=teacher, name="体育(4)", chosen=0, limit=1
                        )
                        for i, teacher, s in reversed(g.TARGETS)
                    ]

                async def select_course(self, c):
                    events.append((c.id, t[0]))
                    if len(events) - 3 <= full:
                        raise g.CourseIsFull("mock")

                async def release(self):
                    pass

            with tempfile.TemporaryDirectory() as tmp:
                d = Path(tmp) / "GDUTMeow/GDUTCourseGrabber/v3"
                d.mkdir(parents=True)
                (d / "account.json").write_text(
                    json.dumps([{"username": "offline", "password": "fake"}])
                )
                with (
                    patch.dict(os.environ, LOCALAPPDATA=tmp),
                    patch.object(g, "D", Path(tmp)),
                    patch.object(g, "now", lambda: t[0]),
                    patch.object(g, "say", lambda _: None),
                    patch.object(g, "SessionClient", Fake),
                    patch.object(network_check, "precheck", side_effect=net) as network,
                    patch.object(g.clock_source, "calibrate", sync),
                    patch.object(asyncio, "sleep", wait),
                ):
                    res = await g.main(True)
                    network.assert_awaited_once()
                    self.assertEqual(
                        events,
                        [
                            ("clock", g.FINAL - timedelta(minutes=1)),
                            ("login", g.FINAL),
                            ("read", g.FINAL),
                        ]
                        + [(i, g.START) for i in [101, 102, 103, 104][: full + 1]],
                    )
                    if full < 4:
                        self.assertIn("成功", res)
                        self.assertIn("不重复提交", await g.main(True))
                    else:
                        self.assertIn("已满", res)

        for full in range(5):
            with self.subTest(full=full):
                await run_case(full)


if __name__ == "__main__":
    unittest.main()
