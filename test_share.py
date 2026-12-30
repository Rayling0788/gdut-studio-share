"""Public build: no live account, login or network."""

import asyncio
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import gdut_run as g


class ShareTests(unittest.IsolatedAsyncioTestCase):
    async def simulate(self, outcomes, groups=True):
        a = [1, "甲", "A"]
        b = [2, "乙", "B"]
        c = [3, "丙", "C"]
        settings = dict(start="2099-01-01 12:00:00", username="offline")
        if groups:
            settings.update(groups=[[a, b], [c]], target_count=2)
        else:
            settings.update(courses=[a, b, c])
        g.configure(settings)
        seen = []
        tick = 0

        async def wait(sec):
            nonlocal tick
            tick += sec

        async def submit(course):
            nonlocal tick
            seen.append((course.id, tick))
            tick += 0.25
            err = outcomes[(len(seen) - 1) % len(outcomes)]
            if err:
                raise err

        client = SimpleNamespace(select_course=submit)
        ordered = [
            (SimpleNamespace(id=i, teacher=t), title) for i, t, title in g.TARGETS
        ]
        with (
            tempfile.TemporaryDirectory() as d,
            patch.object(g, "say"),
            patch.object(g, "time", SimpleNamespace(monotonic=lambda: tick)),
            patch.object(asyncio, "sleep", wait),
        ):
            marker = Path(d) / "run.txt"
            result = await g.select(
                client,
                ordered,
                marker,
                lambda: g.START + g.timedelta(seconds=tick),
                guarded=True,
            )
            if marker.with_suffix(".pending").exists() and groups:
                self.assertIn(
                    "不重复提交",
                    await g.select(
                        client, ordered, marker, lambda: g.START, guarded=True
                    ),
                )
            return seen, result

    async def test_pause_across_groups(self):
        seen, result = await self.simulate([None, g.CourseIsFull("full"), None])
        self.assertEqual(seen, [(1, 0), (2, 1.25), (3, 2.5)])
        self.assertIn("选课成功", result)

    async def test_sport(self):
        seen, result = await self.simulate([g.CourseIsFull("full"), None], False)
        self.assertEqual(seen, [(1, 0), (2, 1.25)])
        self.assertIn("选课成功", result)

    async def test_cap(self):
        seen, result = await self.simulate([g.NotSelectionTime("early")])
        self.assertEqual([i for i, t in seen], [1, 2] * 15)
        self.assertIn("30", result)

    async def test_uncertain(self):
        for group in [True, False]:
            seen, result = await self.simulate([TimeoutError(), None], group)
            self.assertEqual(len(seen), 1)
            self.assertIn("未确认", result)

    async def test_rate_limit(self):
        err = g.httpx.HTTPStatusError(
            "limited",
            request=g.httpx.Request("POST", "https://offline.invalid"),
            response=g.httpx.Response(429),
        )
        seen, result = await self.simulate([err, None])
        self.assertIn("限制请求频率", result)
        self.assertEqual(len(seen), 1)


class FirstUse(unittest.TestCase):
    def test_notice(self):
        import studio as ui

        app = ui.QApplication.instance() or ui.QApplication([])

        def review(d):
            button = next(
                b for b in d.findChildren(ui.QPushButton) if b.text() == "继续使用"
            )
            self.assertFalse(button.isEnabled())
            d.findChild(ui.QCheckBox).click()
            self.assertTrue(button.isEnabled())
            self.assertIn(
                "GDUTStudioShare", d.findChild(ui.QPlainTextEdit).toPlainText()
            )
            return 0

        with patch.object(ui.QDialog, "exec", review):
            self.assertFalse(ui.notice())
