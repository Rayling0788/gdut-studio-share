# GDUT Studio · 广工选课分享版

适用于 Windows x64 的广东工业大学非官方选课客户端。支持从教务系统导入课程、排列体育课志愿、按优先组选择多门选修课。无需安装 Python。

**[下载 Windows 版 v1.2.0（ZIP，约 58 MB）](https://github.com/Rayling0788/gdut-studio-share/releases/download/v1.2.0/GDUT-Studio-Share-1.2.0-Windows-x64.zip)**　·　[发布记录](https://github.com/Rayling0788/gdut-studio-share/releases)　·　[隐私与使用须知](NOTICE.md)

> 请先确认学校允许使用此类工具，仅使用本人账号。此版本已通过离线测试，未在真实选课时段验证。软件未签名，不能保证选课成功。

![选课计划界面，展示三组示例课程与底部任务状态栏](docs/plan.png)

## 第一次使用

1. **完整解压**下载的 ZIP，打开文件夹内的 `GDUT Studio.exe`。请保留同目录的 `GDUT-Bridge.exe` 和 `_internal`。GitHub 的 `Source code` 压缩包只包含源码。
2. 阅读使用须知，在「教务账号」中填写本人的学号和统一认证密码。保存时不会登录。
3. 打开「选课计划」，选择模式，替换所有示例课程和时间。点击「从教务导入」，搜索课程名、教师或教学任务编号，双击添加。导入和核对只读取前 1000 个教学班。
4. 设置**北京时间**和目标门数，保存后点「离线检查」。如需验证登录和教学班，再点「联网核对」。这两步均不会提交选课。
5. 建议开选前至少 10 分钟点击「启动任务」并确认。保持电脑唤醒、联网，不要同时运行其他选课工具。**只保存计划不会自动启动。**

## 志愿怎样排序

| 模式 | 尝试顺序 | 停止条件 |
| --- | --- | --- |
| 体育单选 | 按列表从上到下，教务明确提示满员才换下一门 | 选中一门即停 |
| 分组选修 | 从第 1 组开始，组内按填写顺序轮询。成功、满员或时间冲突的课程退出轮询，当前组用尽才进入下一组 | 所有组累计达到目标门数即停 |

例如目标为 2 门，第一组填 A、B、C，第二组填 D、E。A 成功后继续尝试 B；若 B 和 C 都满员，才转到 D。若 B 尚未开放，它会排到当前组末尾继续等，不会直接跳到下一组。

体育课若只显示「体育(4)」，请结合教师和教学任务编号确认具体班级。

## 任务运行时

以中午 12 点开选为例，底部任务栏会显示当前阶段，详情见「运行记录」。

| 北京时间 | 程序动作 |
| --- | --- |
| 11:50 | 检查教务和统一认证入口的连通性 |
| 11:54 | 校准本次运行的计时，不修改 Windows 时钟 |
| 11:55 | 登录并核对课程，验证通过后等待开选 |
| 12:00 | 开始按志愿顺序提交 |
| 12:05 | 不再发起新尝试 |

- **提交限制**　同一次任务的所有志愿合计最多尝试 30 次。上一次提交结束后至少等待 1 秒。此限制由分享版设置。
- **结果不明**　若出现限流、认证异常或回执丢失，程序停止。请先核对教务课表，避免重复提交。
- **手动停止**　点击底部「停止任务」。运行中关闭窗口只会最小化。已经发出的请求无法撤回。

## 隐私与可选 AI 接入

分享版使用独立目录 `%LOCALAPPDATA%\GDUTStudioShare`，不会自动导入其他版本的账号或计划。账号凭据通过 Windows DPAPI 加密，课程计划与运行记录以明文保存在本机。请勿分享数据目录、登录截图、Cookie 或未脱敏的日志。

**MCP 默认关闭。** 使用普通选课功能不需要配置 AI。需要时在「AI 接入」开启权限，点击「复制 MCP 配置」，粘贴到可信客户端。移动程序目录后请重新复制配置。

| MCP 工具 | 功能 |
| --- | --- |
| `get_plan` | 查看已保存计划，初次使用时返回示例 |
| `check_plan` | 离线检查计划 |
| `get_status` | 查询运行状态和待审草稿 |
| `propose_plan` | 提出选修分组草稿，需在桌面端审核、导入并保存 |

这些工具不提供密码读取、登录或正式提交操作。关闭开关后，已有连接的后续工具调用也会被拒绝。AI 客户端可能将已读取的信息发送至其服务商。

## 校验与源码构建

在下载目录打开 PowerShell，运行以下命令并与下方 SHA-256 对照。

```powershell
Get-FileHash .\GDUT-Studio-Share-1.2.0-Windows-x64.zip -Algorithm SHA256
```

```text
04320042e8061622d686c64506324fd657808f40eb7db18607a1bbcbef32b653
```

开发环境为 Windows x64、Python 3.14。下载仓库源码后在根目录执行以下命令。

```powershell
py -3.14 -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements-studio.txt
.venv/Scripts/python.exe -m unittest test_offline test_studio test_share
.venv/Scripts/python.exe -m PyInstaller --noconfirm studio.spec
.venv/Scripts/python.exe test_studio.py "dist/GDUT Studio Share/GDUT-Bridge.exe"
```

分享版入口为 `studio.py`。请勿将兼容旧版的 `gdut_run.py` 单独作为分享版入口，其独立运行时不具备上述全部保护。

## 致谢与许可

基于 [GDUTMeow/gdut-course-grabber v3.5.1](https://github.com/GDUTMeow/gdut-course-grabber/tree/v3.5.1) 的模型、教务客户端与选课核心开发。项目按 [AGPL-3.0](LICENSE) 分发，保留[上游许可](vendor/LICENSE)。Qt / PySide6 等第三方组件遵循各自许可。
