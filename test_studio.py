"""Offline integration tests, including real MCP stdio and isolated Windows vault."""

import sys, os, tempfile, unittest, json, asyncio
from pathlib import Path
from unittest.mock import patch
import studio_core as c
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def exercise(binary=None):
    with tempfile.TemporaryDirectory() as td:
        env = {**os.environ, "LOCALAPPDATA": td, "PYTHONUTF8": "1"}
        if binary:
            env["PATH"] = os.environ["SystemRoot"] + r"\System32"
            for name in ("PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV"):
                env.pop(name, None)
        params = StdioServerParameters(
            command=str(binary or sys.executable),
            args=["--mcp"] if binary else [str(c.BASE / "studio_core.py"), "--mcp"],
            env=env,
            cwd=td,
        )
        async with stdio_client(params) as (r, w):
            async with ClientSession(r, w) as s:
                await s.initialize()
                names = {t.name for t in (await s.list_tools()).tools}
                assert names == {
                    "get_plan",
                    "get_status",
                    "check_plan",
                    "propose_plan",
                }, names

                async def call(name, args=None):
                    v = await s.call_tool(name, args or {})
                    assert not v.isError, v.content
                    return v.structuredContent or json.loads(v.content[0].text)

                data = Path(td) / "GDUTStudioShare"
                assert (await s.call_tool("get_plan", {})).isError
                data.mkdir(exist_ok=True)
                (data / "notice-v1.accepted").write_bytes(b"v1")
                (data / "mcp.enabled").write_bytes(b"yes")
                original = await call("get_plan")
                assert (
                    "username" not in original
                    and (await call("check_plan"))["goal"] == 2
                )
                assert not (await call("get_status"))["running"]
                args = {
                    "start": "2099-01-01 12:00:00",
                    "target_count": 1,
                    "groups": [[dict(task_id=888, teacher="甲", name="离线测试")]],
                }
                assert not (await call("propose_plan", args))["active_plan_changed"]
                assert (await call("get_status"))["proposal_pending"]
                assert (await call("get_plan")) == original
                args["target_count"] = 0
                assert (await s.call_tool("propose_plan", args)).isError
                assert (
                    json.loads(
                        (Path(td) / "GDUTStudioShare/proposal.json").read_bytes()
                    )["target_count"]
                    == 1
                )
                (data / "mcp.enabled").unlink()
                for tool in names:
                    assert (
                        await s.call_tool(tool, args if tool == "propose_plan" else {})
                    ).isError
                print("MCP verified:", sorted(names))


class StudioTests(unittest.TestCase):
    def test_stdio(self):
        asyncio.run(exercise())

    def test_vault(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(c, "VAULT", Path(tmp) / "vault"),
        ):
            c.set_account("offline", "offline-test-password")
            self.assertNotIn(b"offline-test-password", c.VAULT.read_bytes())
            self.assertEqual(c.account()["password"], "offline-test-password")

    def test_lock(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(c, "LOCK", Path(tmp) / "lock"),
        ):
            with c.acquire():
                self.assertTrue(c.busy())
            self.assertFalse(c.busy())

    def test_sport_and_task_bar(self):
        import studio as ui
        from types import SimpleNamespace

        app = ui.QApplication.instance() or ui.QApplication([])
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(c, "PLAN", Path(tmp) / "plan"),
            patch.object(c, "DRAFT", Path(tmp) / "draft"),
            patch.object(c, "VAULT", Path(tmp) / "vault"),
        ):
            w = ui.Window()
            w.ask = lambda _: True
            w.mode.setCurrentIndex(1)
            self.assertFalse(w.fetchbtn.isHidden())
            sample = [
                [12, "甲", "体育(4)[周二56，篮球]", 3, 24],
                [13, "乙", "历史", 1, 20],
                [14, "丙", "体育(4)", 4, 24],
            ]

            def choose(d):
                table = d.findChild(ui.QTableWidget)
                self.assertEqual(table.rowCount(), 2)
                self.assertTrue(d.findChild(ui.QSpinBox).isHidden())
                for i in (1, 0, 1):
                    table.cellDoubleClicked.emit(i, 0)
                return 1

            with patch.object(ui.QDialog, "exec", choose):
                w.picker(sample)
            self.assertEqual([r[1] for r in w.rows], [14, 12])
            w.config()
            self.assertEqual(
                len(
                    c.g.match(
                        [
                            SimpleNamespace(id=n, teacher=t, name=s)
                            for n, t, s, *_ in sample
                        ]
                    )
                ),
                2,
            )
            self.assertFalse(w.stopbtn.isEnabled())
            w.args = lambda _: [
                "-u",
                "-c",
                "import time;print('PHASE 等待开选');time.sleep(8)",
            ]
            w.start_task("--run")
            proc = w.proc
            self.assertTrue(proc.waitForReadyRead(3000))
            self.assertIn("等待开选", w.state.text())
            for idx in range(4):
                w.page(idx)
                self.assertFalse(w.stopbtn.isHidden())
                self.assertTrue(w.stopbtn.isEnabled())
                self.assertFalse(w.go.isEnabled())
            w.stop()
            proc.waitForFinished(3000)
            self.assertIn("已停止", w.state.text())
            self.assertTrue(w.go.isEnabled())
            self.assertFalse(w.stopbtn.isEnabled())
            for flag, code, title in [
                ("--check", 0, "核对通过"),
                ("--run", 2, "任务未完成"),
                ("--run", 1, "任务失败"),
                ("--run", 0, "选课成功"),
            ]:
                w.args = lambda _, code=code: [
                    "-u",
                    "-c",
                    f"print('PHASE 登录验活');print('PHASE 正在选课');raise SystemExit({code})",
                ]
                w.start_task(flag)
                self.assertTrue(w.proc.waitForFinished(3000))
                self.assertIn(title, w.state.text())
            self.assertIn("登录验活", w.log.toPlainText())
            self.assertIn("正在选课", w.log.toPlainText())
            w.close()

    def test_window(self):
        import studio as ui

        app = ui.QApplication.instance() or ui.QApplication([])
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(c, "PLAN", Path(tmp) / "plan"),
            patch.object(c, "DRAFT", Path(tmp) / "draft"),
            patch.object(c, "VAULT", Path(tmp) / "vault"),
        ):
            w = ui.Window()
            w.tell = lambda msg: None
            w.ask = lambda msg: True
            w.launch(True)
            self.assertIsNone(w.proc)
            w.move(1)
            self.assertTrue(w.save())
            self.assertEqual(c.plan()["groups"][0][0][0], 102)
            c.save(c.DRAFT, dict(c.plan(), target_count=1))
            w.tick()
            w.import_draft()
            self.assertEqual(w.goal.value(), 1)
            self.assertEqual(c.plan()["target_count"], 2)
            w.close()


if __name__ == "__main__":
    asyncio.run(exercise(Path(sys.argv[1]).resolve()))
