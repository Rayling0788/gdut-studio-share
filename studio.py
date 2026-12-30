"""GDUT Studio · Windows standalone desktop."""

import json, sys, math
from pathlib import Path
from PySide6.QtCore import (
    Qt,
    QDateTime,
    QTimer,
    QProcess,
    QSize,
    QLockFile,
    QProcessEnvironment,
)
from PySide6.QtGui import (
    QColor,
    QPainter,
    QPen,
    QLinearGradient,
    QPainterPath,
    QIcon,
    QPixmap,
    QFont,
)
from PySide6.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QLabel,
    QPushButton,
    QFrame,
    QVBoxLayout,
    QHBoxLayout,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QAbstractItemView,
    QLineEdit,
    QDateTimeEdit,
    QSpinBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QMessageBox,
    QPlainTextEdit,
    QComboBox,
    QCheckBox,
    QStyleFactory,
)
from PySide6.QtSvg import QSvgRenderer
import studio_core as core

STYLE = """
*{font-family:"Microsoft YaHei UI";font-size:14px;color:#202639}
QMainWindow,QWidget#body{background:#f5f6fb}
QFrame#rail,QFrame#panel,QDialog{background:#fff}
QFrame#rail{border-right:1px solid #e5e7f0}
QFrame#panel{border:1px solid #e6e8f1;border-radius:16px}
QLabel{background:transparent}
QLabel#title{font-size:25px;font-weight:700}
QLabel#h{font-size:17px;font-weight:700}
QLabel#soft{color:#72798e;font-size:13px}
QLabel#micro{font-size:12px;font-weight:600;color:#8990a5}
QLabel#tag{color:#25765e;background:#def7ec;padding:6px 12px;border-radius:13px;font-size:12px;font-weight:600}
QPushButton{background:white;border:1px solid #e0e3ef;border-radius:9px; padding:8px 14px;font-weight:500}
QPushButton:hover{background:#f1f0ff;color:#5241d7;border-color:#c4bef9}
QPushButton#main{background:#5849dc;color:white;border:1px solid #5849dc;font-weight:600}
QPushButton#main:hover{background:#493ac6}
QPushButton#danger:enabled{color:#ba2544;background:#fff1f3;border-color:#f6b3bd}
QPushButton#danger:disabled,QPushButton#main:disabled{color:#939bad;background:#f2f3f8;border-color:#e1e4ed}
QPushButton#nav{padding:13px 17px;text-align:left;background:transparent;color:#626a81;border:none;border-radius:11px;font-weight:500}
QPushButton#nav:hover{background:#f6f6fb}
QPushButton#nav:checked{color:#493ad1;background:#eeecff;font-weight:700}
QPushButton#flat{background:transparent;color:#5947d7;border:none;padding:6px}
QPushButton#flat:hover{background:#efedff}
QPushButton:disabled{color:#a1a6b8;background:#f1f2f7;border-color:#eaecf2}
QLineEdit,QSpinBox,QDateTimeEdit,QComboBox,QPlainTextEdit{border:1px solid #dfe2ec;border-radius:8px;background:#fafbfe;padding:7px;selection-background-color:#6858df}
QLineEdit:focus,QDateTimeEdit:focus,QSpinBox:focus,QComboBox:focus{border-color:#8275ed}
QTableWidget{border:none;background:white;outline:none;gridline-color:#eef0f7}
QTableWidget::item{border-bottom:1px solid #eff0f6;padding-left:8px}
QTableWidget::item:selected{background:#f3f1ff;color:#4537ac}
QHeaderView::section{background:#f7f8fc;border:none;color:#767e94;font-size:12px;font-weight:600;padding:9px 8px}
QToolTip{background:white;color:#273151}
"""

PATHS = {
    "plan": "M5 4h14v17H5z M8 2v4m8-4v4 M8 10h8 M8 14h8 M8 18h4",
    "log": "M4 5h16v14H4z M8 10l3 2-3 2m5 0h3",
    "user": "M16 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0 M4 21a8 7 0 0 1 16 0",
    "ai": "M10 3Q11 11 19 12Q11 13 10 21Q9 13 1 12Q9 11 10 3Z M19 2v6m-3-3h6",
    "add": "M12 5v14M5 12h14",
    "up": "M6 12l6-6 6 6M12 6v13",
    "down": "M6 12l6 6 6-6M12 18V5",
    "play": "M7 4l12 8-12 8z",
    "check": "M4 12l5 5L20 6",
    "save": "M4 4h12l4 4v12H4z M8 4v6h8V4M8 20v-6h8v6",
    "edit": "M4 20l1-5L17 3l4 4L9 19z M14 6l4 4",
    "del": "M4 6h16 M9 3h6 M6 6l1 15h10l1-15 M10 10v7m4-7v7",
}


def graphic(key, color="#656d89"):
    if key == "logo":
        svg = '<svg width="64" height="64" xmlns="http://www.w3.org/2000/svg"><rect width="64" height="64" rx="17" fill="#5b4ce3"/><path d="M10 26L32 14L54 26L32 38Z" fill="white"/><path d="M16 34L32 43L48 34V42L32 51L16 42Z" fill="#99f0db"/></svg>'
    else:
        svg = f'<svg width="24" height="24" xmlns="http://www.w3.org/2000/svg"><path d="{PATHS[key]}" fill="none" stroke="{color}" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round"/></svg>'
    px = QPixmap(128, 128)
    px.fill(Qt.transparent)
    painter = QPainter(px)
    QSvgRenderer(svg.encode()).render(painter)
    painter.end()
    return QIcon(px)


def layout(parent=None, h=False, pad=0, gap=10):
    box = (QHBoxLayout if h else QVBoxLayout)(parent)
    box.setContentsMargins(pad, pad, pad, pad)
    box.setSpacing(gap)
    return box


def txt(s, name=""):
    w = QLabel(s)
    w.setTextFormat(Qt.PlainText)
    w.setObjectName(name)
    return w


def button(text, fn, kind="", icon=None):
    w = QPushButton(text)
    w.setObjectName(kind)
    w.setCursor(Qt.PointingHandCursor)
    if icon:
        w.setIcon(graphic(icon, "white" if kind == "main" else "#6659cf"))
        w.setIconSize(QSize(17, 17))
    w.clicked.connect(lambda: fn())
    return w


def card(parent, pad=20):
    w = QFrame()
    w.setObjectName("panel")
    parent.addWidget(w)
    return layout(w, pad=pad, gap=14)


class Banner(QFrame):
    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w = self.width()
        h = self.height()
        path = QPainterPath()
        path.addRoundedRect(0, 0, w, h, 18, 18)
        p.setClipPath(path)
        gradient = QLinearGradient(0, 0, w, h)
        for at, col in [(0, "#373285"), (0.55, "#5443cb"), (1, "#8171f4")]:
            gradient.setColorAt(at, QColor(col))
        p.fillPath(path, gradient)
        for i in range(25):
            curve = QPainterPath()
            curve.moveTo(w * 0.42, h + 12 + i * 3)
            curve.cubicTo(
                w * 0.76, h - 30 - i * 8, w * 0.78, h + 135 - i * 4, w + 20, -10 - i * 4
            )
            p.setPen(QPen(QColor(194, 225, 255, 75), 1.1))
            p.drawPath(curve)
        p.translate(w - 104, h // 2)
        p.rotate(-12)
        p.setPen(Qt.NoPen)
        for y, col in [(18, "#99efe2"), (6, "#afa8ff"), (-6, "#f7f6ff")]:
            p.setBrush(QColor(col))
            p.drawRoundedRect(-42, y - 29, 84, 55, 9, 9)
        p.setPen(QPen(QColor("#6653d9"), 4, Qt.SolidLine, Qt.RoundCap))
        for y, n in [(-21, 17), (-10, 31), (1, 23)]:
            p.drawLine(-26, y, -26 + n, y)
        p.setBrush(QColor("#41c9aa"))
        p.setPen(Qt.NoPen)
        p.drawEllipse(13, -4, 35, 35)
        p.setPen(QPen(Qt.white, 3, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(23, 13, 29, 19)
        p.drawLine(29, 19, 39, 8)
        p.end()


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("广工选课  ·  GDUT Studio 分享版")
        self.setWindowIcon(graphic("logo"))
        self.resize(1180, 816)
        self.setMinimumSize(1010, 695)
        self.proc = None
        self.dirty = False
        self.loaded = False
        self.draft = None
        body = QWidget()
        body.setObjectName("body")
        self.setCentralWidget(body)
        base = layout(body, True, gap=0)
        rail = QFrame()
        rail.setObjectName("rail")
        rail.setFixedWidth(197)
        base.addWidget(rail)
        nav = layout(rail, pad=16, gap=7)
        nav.setContentsMargins(14, 27, 14, 24)
        brand = layout(h=True)
        logo = txt("")
        logo.setPixmap(graphic("logo").pixmap(40, 40))
        brand.addWidget(logo)
        words = layout(gap=0)
        words.addWidget(txt("广工选课", "h"))
        words.addWidget(txt("STUDIO  /  分享版", "micro"))
        brand.addLayout(words)
        brand.addStretch()
        nav.addLayout(brand)
        nav.addSpacing(33)
        nav.addWidget(txt("   工作台", "micro"))
        nav.addSpacing(3)
        self.nav = []
        self.stack = QStackedWidget()
        self.pages = []
        for i, (title, key) in enumerate(
            [
                ("选课计划", "plan"),
                ("运行记录", "log"),
                ("教务账号", "user"),
                ("AI 接入", "ai"),
            ]
        ):
            b = button("  " + title, lambda idx=i: self.page(idx), "nav", key)
            b.setCheckable(True)
            self.nav.append(b)
            nav.addWidget(b)
            w = QWidget()
            self.stack.addWidget(w)
            lay = layout(w, pad=28, gap=16)
            lay.setContentsMargins(28, 24, 28, 22)
            self.pages.append(lay)
        nav.addStretch()
        self.acct = button("", lambda: self.page(2), "flat", "user")
        nav.addWidget(self.acct)
        nav.addWidget(button("隐私与使用说明", lambda: notice(self), "flat"))
        nav.addWidget(txt("    GDUTMeow   /   v3.5.1", "micro"))
        content = layout(gap=0)
        content.addWidget(self.stack, 1)
        base.addLayout(content, 1)
        page = self.pages[0]
        title = layout(h=True)
        title.addWidget(txt("选课计划", "title"))
        title.addStretch()
        self.clock = txt("", "soft")
        title.addWidget(self.clock)
        title.addSpacing(8)
        self.info = txt("", "soft")
        title.addWidget(self.info)
        page.addLayout(title)
        banner = Banner()
        banner.setFixedHeight(116)
        box = layout(banner, pad=20, gap=3)
        box.setContentsMargins(25, 14, 16, 14)
        self.heading = txt("")
        self.heading.setStyleSheet("color:white;font-size:23px;font-weight:700")
        self.summary = txt("")
        self.summary.setStyleSheet("color:#e3e3ff;font-size:13px")
        box.addStretch()
        box.addWidget(self.heading)
        box.addWidget(self.summary)
        box.addStretch()
        page.addWidget(banner)
        controls = layout(h=True)
        self.mode = QComboBox()
        self.mode.addItems(["分组选修", "体育单选"])
        self.when = QDateTimeEdit()
        self.when.setDisplayFormat("yyyy-MM-dd  HH:mm:ss")
        self.when.setCalendarPopup(True)
        self.when.setMinimumWidth(207)
        self.goal = QSpinBox()
        self.goal.setRange(1, 1000)
        self.goal.setFixedWidth(76)
        for t, x in [
            ("模式", self.mode),
            ("开选时间", self.when),
            ("目标门数", self.goal),
        ]:
            controls.addWidget(txt(t, "soft"))
            controls.addWidget(x)
            controls.addStretch()
        self.savebtn = button("保存", self.save, "", "save")
        controls.addWidget(self.savebtn)
        page.addLayout(controls)
        c = card(page, 16)
        page.setStretch(page.count() - 1, 1)
        line = layout(h=True)
        line.addWidget(txt("志愿顺序", "h"))
        self.count = txt("", "soft")
        line.addWidget(self.count)
        line.addStretch()
        self.actions = []
        for name, fn, icon in [
            ("上移", lambda: self.move(-1), "up"),
            ("下移", lambda: self.move(1), "down"),
            ("编辑", lambda: self.edit(False), "edit"),
            ("移除", self.remove, "del"),
            ("手动添加", lambda: self.edit(True), "add"),
        ]:
            b = button(name, fn, "flat", icon)
            self.actions.append(b)
            line.addWidget(b)
        c.addLayout(line)
        self.fetchbtn = button("从教务导入", self.fetch, "main", "add")
        line.addWidget(self.fetchbtn)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(
            [" 优先组", "组内顺序", "课程名称", "授课教师", "教学任务编号"]
        )
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(45)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setShowGrid(False)
        self.table.setFocusPolicy(Qt.NoFocus)
        head = self.table.horizontalHeader()
        head.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        for j, w in enumerate([108, 102, 190, 128, 146]):
            self.table.setColumnWidth(j, w)
        head.setSectionResizeMode(2, QHeaderView.Stretch)
        self.table.cellDoubleClicked.connect(lambda *_: self.edit(False))
        c.addWidget(self.table, 1)
        line = layout(h=True)
        self.clearbtn = button("清空列表", self.clear, "flat")
        line.addWidget(self.clearbtn)

        line.addStretch()
        self.hint = txt("", "soft")
        line.addWidget(self.hint)
        c.addLayout(line)
        bar = QFrame()
        bar.setStyleSheet(
            "QFrame#taskbar{background:white;border-top:1px solid #e4e6f0}"
        )
        bar.setObjectName("taskbar")
        content.addWidget(bar)
        foot = layout(bar, True, gap=10)
        foot.setContentsMargins(24, 15, 24, 15)
        self.state = txt("")
        foot.addWidget(self.state)
        self.detail = txt("", "soft")
        self.detail.setMinimumWidth(0)
        self.detail.setSizePolicy(
            self.detail.sizePolicy().Policy.Ignored,
            self.detail.sizePolicy().Policy.Preferred,
        )
        foot.addWidget(self.detail, 1)
        self.verify = button("离线检查", self.check, "", "check")
        self.readbtn = button("联网核对", lambda: self.launch(False))
        self.go = button("启动任务", lambda: self.launch(True), "main", "play")
        self.stopbtn = button("停止任务", self.stop, "danger")
        for x in (self.verify, self.readbtn, self.go, self.stopbtn):
            foot.addWidget(x)
        self.stopbtn.setEnabled(False)
        self.stopping = False
        self.flag = None
        self.set_status("未启动", "尚未运行选课任务")
        self.subpages()
        self.mode.currentIndexChanged.connect(self.switch)
        self.when.dateTimeChanged.connect(self.modified)
        self.goal.valueChanged.connect(self.modified)
        self.populate(core.plan())
        self.page(0)
        self.tick()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(900)

    def subpages(self):
        p = self.pages[1]
        p.addWidget(txt("运行记录", "title"))
        c = card(p)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(1500)
        c.addWidget(self.log)
        self.log.appendPlainText("已就绪。启动应用不会自动联网。")
        p = self.pages[2]
        p.addWidget(txt("教务账号", "title"))
        c = card(p, 26)
        c.addWidget(txt("校内统一认证", "h"))
        c.addWidget(
            txt(
                "凭据仅保存在此电脑，由 Windows 当前用户加密。保存不会触发登录。",
                "soft",
            )
        )
        self.accountNote = txt("")
        c.addWidget(self.accountNote)
        self.user = QLineEdit()
        self.user.setPlaceholderText("学号")
        self.password = QLineEdit()
        self.password.setPlaceholderText("统一认证密码")
        self.password.setEchoMode(QLineEdit.Password)
        c.addWidget(self.user)
        c.addWidget(self.password)
        row = layout(h=True)
        self.bindbtn = button("加密保存", self.bind, "main")
        row.addWidget(self.bindbtn)
        self.forget = button("移除账号", self.unbind, "danger")
        row.addWidget(self.forget)
        row.addStretch()
        c.addLayout(row)
        p.addStretch()
        p = self.pages[3]
        p.addWidget(txt("AI 接入", "title"))
        c = card(p)
        c.addWidget(txt("本地 MCP   /   stdio", "h"))
        c.addWidget(
            txt(
                "可查看计划、离线检查、查询任务状态和提议新分组。AI 不能通过这些工具读取凭据或提交选课。",
                "soft",
            )
        )
        self.permission = QCheckBox("允许本机 MCP 客户端访问课程计划及提交草稿")
        self.permission.setChecked(core.MCP_ON.is_file())
        self.permission.clicked.connect(self.toggle_mcp)
        c.addWidget(self.permission)
        self.snippet = QPlainTextEdit()
        self.snippet.setReadOnly(True)
        self.snippet.setMaximumHeight(125)
        self.snippet.setPlainText(
            json.dumps(
                {
                    "mcpServers": {
                        "gdut-studio-share": {
                            "command": self.exe(),
                            "args": self.args("--mcp"),
                        }
                    }
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        c.addWidget(self.snippet)
        c.addWidget(button("复制 MCP 配置", self.copy_config))
        c = card(p)
        c.addWidget(txt("待审核草稿", "h"))
        self.proposal = QPlainTextEdit()
        self.proposal.setReadOnly(True)
        c.addWidget(self.proposal)
        line = layout(h=True)
        self.accept = button("导入编辑区", self.import_draft, "main")
        line.addWidget(self.accept)
        line.addWidget(button("丢弃草稿", self.reject))
        line.addStretch()
        c.addLayout(line)

    def toggle_mcp(self, on):
        if on and not self.ask(
            "AI 客户端可以读取课程、教师和时间，并写入待审核草稿。客户端可能将这些内容发给其服务商。确认开启？"
        ):
            self.permission.setChecked(False)
            return
        try:
            if on:
                core.atomic(core.MCP_ON, b"yes")
            else:
                core.MCP_ON.unlink(missing_ok=True)
        except OSError:
            self.permission.setChecked(core.MCP_ON.is_file())
            self.tell("无法保存设置，请检查本机目录权限。")

    def exe(self):
        return (
            str(Path(sys.executable).with_name("GDUT-Bridge.exe"))
            if getattr(sys, "frozen", False)
            else sys.executable
        )

    def args(self, flag):
        return (
            [flag]
            if getattr(sys, "frozen", False)
            else [str(core.BASE / "studio_core.py"), flag]
        )

    def page(self, i):
        self.stack.setCurrentIndex(i)
        for j, b in enumerate(self.nav):
            b.setChecked(i == j)

    def tick(self):
        self.clock.setText(
            "北京时间    " + core.g.now().strftime("%m月%d日   %H:%M:%S")
        )
        try:
            stamp = core.DRAFT.stat().st_mtime_ns if core.DRAFT.exists() else 0
            if getattr(self, "stamp", None) != stamp:
                self.draft = (
                    core.clean(json.loads(core.DRAFT.read_bytes())) if stamp else None
                )
                lines = ["暂无草稿。AI 提交的分组建议将在这里显示。"]
                if self.draft:
                    lines = [
                        f"{self.draft['start']}    目标 {self.draft['target_count']} 门"
                    ]
                    for i, group in enumerate(self.draft["groups"], 1):
                        lines += [
                            f"第 {i} 组    {name}   /   {teacher}   /   {num}"
                            for num, teacher, name in group
                        ]
                self.proposal.setPlainText("\n".join(lines))
                self.stamp = stamp
                self.nav[3].setText("  AI 接入    ●" if stamp else "  AI 接入")
        except Exception:
            self.draft = None
            self.proposal.setPlainText("草稿格式错误")

    def copy_config(self):
        QApplication.clipboard().setText(self.snippet.toPlainText())
        self.tell("配置已复制。")

    def tell(self, text):
        QMessageBox.information(self, "广工选课", text)

    def ask(self, text):
        return (
            QMessageBox.question(
                self, "请确认", text, QMessageBox.Yes | QMessageBox.No, QMessageBox.No
            )
            == QMessageBox.Yes
        )

    def reject(self):
        if self.ask("丢弃当前草稿？"):
            core.DRAFT.unlink(missing_ok=True)
            self.tick()

    def import_draft(self):
        if self.draft and self.ask("用此草稿替换编辑区？保存前不影响本地计划。"):
            self.populate(self.draft)
            self.modified()
            self.page(0)

    def bind(self):
        try:
            core.set_account(self.user.text(), self.password.text())
        except Exception:
            return self.tell("保存失败，请检查学号、密码与 Windows 用户权限。")
        finally:
            self.password.clear()
        self.user.clear()
        self.refresh()
        self.tell("已加密保存，尚未联网验证。")

    def unbind(self):
        if self.ask("删除本软件的本地账号？"):
            core.VAULT.unlink(missing_ok=True)
            self.refresh()

    def populate(self, cfg):
        self.loaded = False
        self.mode.setCurrentIndex(int("courses" in cfg))
        self.when.setDateTime(QDateTime.fromString(cfg["start"], "yyyy-MM-dd HH:mm:ss"))
        self.goal.setValue(cfg.get("target_count", 1))
        self.rows = [
            (i, *r)
            for i, group in enumerate(cfg.get("groups") or [cfg.get("courses", [])], 1)
            for r in group
        ]
        self.loaded = True
        self.dirty = False
        self.set_status("未启动", "尚未运行选课任务")
        self.refresh()

    def switch(self, index):
        if not self.loaded:
            return
        if self.rows and not self.ask("更换模式将清空编辑区课程，保存前不影响原计划。"):
            self.mode.blockSignals(True)
            self.mode.setCurrentIndex(1 - index)
            self.mode.blockSignals(False)
            return
        self.rows = []
        self.goal.setValue(1 if index else 2)
        self.changed()

    def modified(self, *unused):
        if self.loaded:
            self.dirty = True
            if not self.proc:
                self.set_status("未启动", "计划已修改，请重新核对")
            self.summary_text()

    def summary_text(self):
        time = self.when.dateTime()
        self.heading.setText(time.toString("MM 月 dd 日    HH:mm:ss") + "   开选")
        self.summary.setText(
            "网络预检  "
            + time.addSecs(-600).toString("HH:mm:ss")
            + "      /      校时  "
            + time.addSecs(-360).toString("HH:mm:ss")
            + "      /      登录验活  "
            + time.addSecs(-300).toString("HH:mm:ss")
        )
        self.info.setText(
            "查看左侧运行记录"
            if self.proc
            else (
                "有未保存的修改"
                if self.dirty
                else (
                    "示例计划 · 请替换课程"
                    if any(x[2].startswith("示例教师") for x in self.rows)
                    else "已保存到本机"
                )
            )
        )

    def refresh(self, select=0):
        self.table.setRowCount(0)
        self.table.setRowCount(len(self.rows))
        groups = {}
        for i, (rank, n, teacher, title) in enumerate(self.rows):
            groups[rank] = groups.get(rank, 0) + 1
            tag = txt(f"第 {rank} 组")
            fg, bg = [
                ("#5947c6", "#eeebff"),
                ("#007865", "#e1f7f1"),
                ("#9f5a1a", "#fff1de"),
            ][(rank - 1) % 3]
            tag.setStyleSheet(
                f"color:{fg};background:{bg};padding:3px 12px;border-radius:7px;font-size:13px;font-weight:600"
            )
            holder = QWidget()
            lay = layout(holder, True, pad=8)
            lay.addWidget(tag)
            lay.addStretch()
            self.table.setCellWidget(i, 0, holder)
            for j, v in enumerate([f"{groups[rank]:02}", title, teacher, str(n)], 1):
                item = QTableWidgetItem(v)
                item.setForeground(QColor("#273048" if j == 2 else "#707891"))
                self.table.setItem(i, j, item)
        if self.rows:
            self.table.selectRow(min(select, len(self.rows) - 1))
        self.count.setText(f"  {len(groups)} 组   ·   {len(self.rows)} 个教学班")
        self.hint.setText(
            "满员才换下一门，成功一门即停"
            if self.mode.currentIndex()
            else "组内轮询，当前组用尽才进入下一组"
        )
        self.goal.setEnabled(not self.mode.currentIndex() and self.proc is None)
        sport = bool(self.mode.currentIndex())
        self.table.setColumnHidden(0, sport)
        self.table.horizontalHeaderItem(1).setText("志愿顺序" if sport else "组内顺序")
        if sport:
            self.count.setText(f"  {len(self.rows)} 个志愿  ·  选 1 门")
        self.fetchbtn.setText("从教务导入")
        self.acct.setText("  账号已保存" if core.VAULT.exists() else "  添加教务账号")
        self.accountNote.setText(
            "已保存账号，重新填写可替换。"
            if core.VAULT.exists()
            else "还没有添加账号。"
        )
        self.summary_text()

    def changed(self, index=0):
        ranks = {n: i for i, n in enumerate(sorted(set(x[0] for x in self.rows)), 1)}
        self.rows = [(ranks[r], *rest) for r, *rest in self.rows]
        self.modified()
        self.refresh(index)

    def move(self, step):
        i = self.table.currentRow()
        j = i + step
        if i >= 0 and 0 <= j < len(self.rows) and self.rows[i][0] == self.rows[j][0]:
            self.rows[i], self.rows[j] = self.rows[j], self.rows[i]
            self.changed(j)
        else:
            self.tell("移到其他组请双击课程更改组号。")

    def remove(self):
        i = self.table.currentRow()
        if i >= 0:
            self.rows.pop(i)
            self.changed(i)

    def clear(self):
        if self.ask("清空编辑区的所有课程？"):
            self.rows = []
            self.changed()

    def edit(self, new):
        i = self.table.currentRow()
        if self.proc or (not new and i < 0):
            return
        rank, num, teacher, title = (
            (self.rows[-1][0] if self.rows else 1, "", "", "") if new else self.rows[i]
        )
        d = QDialog(self)
        d.setWindowTitle("添加课程" if new else "编辑课程")
        d.setMinimumWidth(410)
        f = QFormLayout(d)
        f.setContentsMargins(24, 20, 24, 20)
        f.setSpacing(14)
        group = QSpinBox()
        group.setRange(
            1,
            1
            if self.mode.currentIndex()
            else min(100, len(set(r[0] for r in self.rows)) + 1),
        )
        group.setValue(rank)
        name = QLineEdit(title)
        who = QLineEdit(teacher)
        number = QLineEdit(str(num))
        for k, x in [
            ("优先组", group),
            ("体育项目" if self.mode.currentIndex() else "课程全名", name),
            ("教师", who),
            ("教学任务编号", number),
        ]:
            f.addRow(k, x)
        b = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        b.button(QDialogButtonBox.Ok).setText("确认")
        b.button(QDialogButtonBox.Cancel).setText("取消")
        b.accepted.connect(d.accept)
        b.rejected.connect(d.reject)
        f.addRow(b)
        while d.exec():
            try:
                row = (
                    group.value(),
                    int(number.text()),
                    who.text().strip(),
                    name.text().strip(),
                )
                if (
                    row[1] <= 0
                    or not all(row[2:])
                    or any(
                        x[1] == row[1] for j, x in enumerate(self.rows) if new or i != j
                    )
                ):
                    raise ValueError
            except ValueError:
                self.tell("请填写名称、教师和不重复的正整数教学任务编号。")
                continue
            if new:
                self.rows.append(row)
            else:
                self.rows[i] = row
            self.rows.sort(key=lambda x: x[0])
            self.changed(self.rows.index(row))
            break

    def config(self):
        groups = {}
        for rank, *row in self.rows:
            groups.setdefault(rank, []).append(row)
        if not groups:
            raise ValueError("请先添加课程。")
        cfg = {"start": self.when.dateTime().toString("yyyy-MM-dd HH:mm:ss")}
        if self.mode.currentIndex():
            cfg["courses"] = groups[1]
        else:
            cfg.update(groups=list(groups.values()), target_count=self.goal.value())
        return core.clean(cfg)

    def save(self):
        try:
            core.save(core.PLAN, self.config())
        except Exception as e:
            self.tell(str(e))
            return False
        self.dirty = False
        self.summary_text()
        return True

    def check(self):
        try:
            issues = core.warnings(self.config())
        except Exception as e:
            return self.tell(str(e))
        self.tell(
            "离线检查\n"
            + "\n".join(issues or ["格式通过。未联网核对账号、教学班或名额。"])
        )

    def launch(self, live):
        if self.proc:
            return
        try:
            cfg = self.config()
            issues = core.warnings(cfg)
            if issues:
                return self.tell("\n".join(issues))
            if core.busy():
                return self.tell("已有任务在运行。")
        except Exception as e:
            return self.tell(str(e))
        prompt = (
            f"北京时间 {cfg['start']}，目标 {self.goal.value()} 门。\n将保存并真实提交。两次尝试至少间隔 1 秒，单次任务最多 30 次。\n限流或回执不明会停止，请核对教务课表。\n请关闭其他选课工具。确认启动？"
            if live
            else "保存并登录教务系统核对教学班？此次不会提交选课。"
        )
        if not self.ask(prompt) or not self.save():
            return
        self.start_task("--run" if live else "--check")

    def fetch(self):
        if self.proc:
            return
        if not core.VAULT.exists():
            return self.tell("请先添加教务账号。")
        if self.ask("登录教务系统查询前 1000 个教学班？仅查询，不会提交选课。"):
            self.start_task("--catalog")

    def picker(self, rows):
        self.page(0)
        if not rows:
            return self.tell("没有返回可选教学班。")
        sports = bool(self.mode.currentIndex())
        if sports:
            rows = [
                r for r in rows if r[2].startswith(("体育", "大学体育", "公共体育"))
            ]
            if not rows:
                return self.tell(
                    "前 1000 条课程中未找到体育教学班，请核对开放时间或手动添加。"
                )
        dialog = QDialog(self)
        dialog.setWindowTitle(
            "体育课导入 · 按添加顺序排列志愿"
            if sports
            else "从教务导入 · 双击添加至所选组"
        )
        dialog.resize(750, 530)
        box = layout(dialog, pad=20)
        top = layout(h=True)
        search = QLineEdit()
        search.setPlaceholderText("搜索课程、教师或教学任务编号")
        rank = QSpinBox()
        rank.setPrefix("第 ")
        rank.setSuffix(" 组")
        top.addWidget(search, 1)
        top.addWidget(rank)
        rank.setVisible(not sports)
        box.addLayout(top)
        grid = QTableWidget(len(rows), 4)
        grid.setHorizontalHeaderLabels(["课程", "教师", "已选 / 容量", "编号"])
        grid.setEditTriggers(QAbstractItemView.NoEditTriggers)
        grid.setSelectionBehavior(QAbstractItemView.SelectRows)
        grid.verticalHeader().hide()
        grid.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        for i, (num, t, n, used, total) in enumerate(rows):
            for j, v in enumerate([n, t, f"{used} / {total}", str(num)]):
                grid.setItem(i, j, QTableWidgetItem(v))

        def filter_rows(q):
            for i, row in enumerate(rows):
                grid.setRowHidden(
                    i,
                    q.strip().casefold() not in " ".join(map(str, row[:3])).casefold(),
                )

        search.textChanged.connect(filter_rows)
        box.addWidget(grid)
        status = txt(f"共 {len(rows)} 个教学班 · 双击添加", "soft")
        box.addWidget(status)

        def update_limit():
            rank.setRange(
                1,
                min(
                    100,
                    1
                    + len(
                        set(r[0] for r in self.rows if not r[2].startswith("示例教师"))
                    ),
                ),
            )

        update_limit()

        def add(i, j):
            num, t, n, *_ = rows[i]
            real = [x for x in self.rows if not x[2].startswith("示例教师")]
            if any(x[1] == num for x in real):
                return status.setText("此教学班已在计划中。")
            if len(real) != len(self.rows) and not self.ask(
                "移除示例课程并加入所选课程？"
            ):
                return
            entry = (1 if sports else rank.value(), num, t, n)
            self.rows = sorted([*real, entry], key=lambda x: x[0])
            self.changed(self.rows.index(entry))
            status.setText(
                f"已添加第 {len(self.rows)} 志愿 · {n}"
                if sports
                else f"已添加至第 {rank.value()} 组 · {n}"
            )
            update_limit()

        grid.cellDoubleClicked.connect(add)
        buttons = layout(h=True)
        buttons.addWidget(
            button(
                "添加选中课程",
                lambda: (
                    add(grid.currentRow(), 0)
                    if grid.currentRow() >= 0
                    and not grid.isRowHidden(grid.currentRow())
                    else status.setText("请先选择课程")
                ),
                "main",
            )
        )
        buttons.addWidget(button("完成", dialog.accept))
        box.addLayout(buttons)
        dialog.exec()

    def set_status(self, stage, detail="", tone="idle"):
        fg, bg = {
            "idle": ("#505c72", "#eef1f7"),
            "active": ("#5140c1", "#edeaff"),
            "ok": ("#08765c", "#ddf8eb"),
            "error": ("#ac2441", "#ffe7ec"),
            "stop": ("#944d08", "#fff0d8"),
        }[tone]
        self.state.setText("●  " + stage)
        self.state.setStyleSheet(
            f"color:{fg};background:{bg};border-radius:10px;padding:8px 13px;font-weight:700"
        )
        self.detail.setText(
            self.detail.fontMetrics().elidedText(
                detail, Qt.ElideRight, max(210, self.detail.width() - 8)
            )
        )
        self.detail.setToolTip(detail)

    def start_task(self, flag):
        if self.proc:
            return
        self.flag = flag
        self.stopping = False
        self.last_line = ""
        self.last_stage = "启动中"
        self.catalog_rows = None
        self.proc = QProcess(self)
        env = QProcessEnvironment.systemEnvironment()
        env.insert("PYTHONUTF8", "1")
        env.insert("PYTHONIOENCODING", "utf-8")
        self.proc.setProcessEnvironment(env)
        self.proc.setProcessChannelMode(QProcess.MergedChannels)
        self.proc.readyReadStandardOutput.connect(self.output)
        self.proc.finished.connect(self.finished)
        self.proc.errorOccurred.connect(self.failed)
        self.controls(True)
        self.set_status(
            {"--run": "启动中", "--check": "联网核对中", "--catalog": "导入中"}.get(
                flag, "自检中"
            ),
            "正在启动选课引擎" if flag == "--run" else "只读操作，不提交选课",
            "active",
        )
        self.log.appendPlainText(
            {"--run": "正在启动…", "--catalog": "正在读取教务课程…"}.get(
                flag, "正在核对…"
            )
        )
        self.proc.start(self.exe(), self.args(flag))

    def output(self):
        while self.proc and self.proc.canReadLine():
            line = bytes(self.proc.readLine()).decode("utf8", "replace").strip()
            if line.startswith("PHASE ") and self.flag == "--run":
                if not self.stopping:
                    self.last_stage = line[6:]
                    self.set_status(
                        self.last_stage,
                        "任务运行中 · 开选 "
                        + self.when.dateTime().toString("HH:mm:ss"),
                        "active",
                    )
                    self.log.appendPlainText("› " + self.last_stage)
            elif line.startswith("CATALOG "):
                self.catalog_rows = json.loads(line[8:])
            else:
                self.last_line = (
                    line[15:] if line[2:3] == "-" and line[8:9] == ":" else line
                )
                self.log.appendPlainText(line)
                if self.last_stage == "正在选课" and not self.stopping:
                    self.set_status(self.last_stage, self.last_line, "active")

    def failed(self, err):
        if err == QProcess.FailedToStart:
            self.last_line = "启动失败，请重新解压完整安装包。"
            self.log.appendPlainText(self.last_line)
            self.finished(1)

    def finished(self, code, *unused):
        if not self.proc:
            return
        self.output()
        self.proc.deleteLater()
        self.proc = None
        self.controls(False)
        if self.stopping:
            self.set_status(
                "已停止",
                "已结束进程，已发出的请求无法撤回"
                if self.flag == "--run"
                else "只读操作已取消",
                "stop",
            )
            self.log.appendPlainText("用户已停止任务。")
        elif code != 0:
            self.set_status(
                {"--catalog": "导入失败", "--check": "核对失败"}.get(
                    self.flag, "任务未完成" if code == 2 else "任务失败"
                ),
                self.last_line or "请查看运行记录",
                "error",
            )
            self.log.appendPlainText("请核对上方信息。")
        else:
            self.set_status(
                {
                    "--catalog": "查询完成",
                    "--check": "核对通过",
                    "--run": "选课成功",
                }.get(self.flag, "自检通过"),
                self.last_line or "已完成教务查询",
                "ok",
            )
            self.log.appendPlainText("任务结束。")
            if self.catalog_rows is not None and not self.stopping:
                self.picker(self.catalog_rows)

    def controls(self, running):
        self.stopbtn.setEnabled(running)
        for w in [
            self.mode,
            self.when,
            self.savebtn,
            self.verify,
            self.go,
            self.readbtn,
            self.bindbtn,
            self.forget,
            self.accept,
            self.clearbtn,
            self.fetchbtn,
            *self.actions,
        ]:
            w.setEnabled(not running)
        self.goal.setEnabled(not running and not self.mode.currentIndex())
        self.go.setText(
            "任务运行中" if running and self.flag == "--run" else "启动任务"
        )
        self.stopbtn.setText(
            "取消查询" if running and self.flag != "--run" else "停止任务"
        )
        self.summary_text()

    def stop(self):
        proc = self.proc
        if not proc or self.stopping:
            return
        if not self.ask(
            "结束任务？已发出的请求无法撤回，请核对课表。"
            if self.flag == "--run"
            else "取消当前只读查询？"
        ):
            return
        if self.proc is proc and proc.state() != QProcess.NotRunning:
            self.stopping = True
            self.stopbtn.setEnabled(False)
            self.set_status("正在停止", "等待进程退出", "stop")
            proc.kill()

    def closeEvent(self, event):
        if self.proc:
            event.ignore()
            self.showMinimized()
        elif self.dirty and not self.ask("放弃未保存的更改？"):
            event.ignore()


def notice(parent=None):
    d = QDialog(parent)
    d.setWindowTitle("GDUT Studio 分享版   /   使用须知")
    d.resize(625, 545)
    box = layout(d, pad=24, gap=14)
    box.addWidget(txt("使用前，请先了解这些事项", "title"))
    content = QPlainTextEdit()
    content.setReadOnly(True)
    content.setPlainText((core.BASE / "NOTICE.md").read_text(encoding="utf8"))
    box.addWidget(content)
    if parent is None:
        agree = QCheckBox("我已阅读，确认仅在学校允许时使用本人账号")
        box.addWidget(agree)
        row = layout(h=True)
        row.addWidget(button("退出", d.reject))
        ok = button("继续使用", d.accept, "main")
        ok.setEnabled(False)
        agree.toggled.connect(ok.setEnabled)
        row.addWidget(ok)
        box.addLayout(row)
    else:
        box.addWidget(button("关闭", d.accept))
    return bool(d.exec())


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setStyle(QStyleFactory.create("Fusion"))
    app.setStyleSheet(STYLE)
    if sys.argv[1:] == ["--self-test"]:
        win = Window()
        win.start_task("--self-test")
        ok = win.proc.waitForFinished(15000)
        sys.exit(0 if ok and "PASS:" in win.log.toPlainText() else 1)
    core.DATA.mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(core.DATA / "studio.lock"))
    if not lock.tryLock(0):
        QMessageBox.information(None, "广工选课", "已有窗口运行，请从任务栏打开。")
        sys.exit(0)
    if not core.CONSENT.is_file():
        if not notice():
            sys.exit(0)
        core.atomic(core.CONSENT, b"v1")
    win = Window()
    win.show()
    sys.exit(app.exec())
