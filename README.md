# WeChat Monitor Clean

微信 PC 4.x 的本地只读监测、时间窗导出与单条 GUI 发送脚本，附带通用 Agent 技能文档。**默认只记录到本地，不调用模型、不上传消息、不自动回复。**

> 仅用于本人有权访问的账号和电脑。消息、昵称与账号 ID 都是敏感数据；不要把生成的 `queue/`、`logs/`、`state/`、`out/`、`exports/` 或真实 `config.json` 上传到公开仓库。

## 功能

- 新消息增量发现：先建立基线，只处理基线之后的新消息。
- 本地 JSONL 队列与游标：支持 `--json`、`--ack`、`--since`、`--limit`。
- 时间窗导出：按开始/结束时间导出，昵称映射、正文截断、XML 卡片摘要。
- 可选提醒通道：默认 `log`；webhook 等通道只有主动配置后才启用。
- 单条 GUI 文本发送：精确匹配联系人、标题核对、预览读回；不群发、失败不自动重试。
- 文件粘贴辅助：默认只粘贴不发送，只有显式 `--send` 才回车。

## 快速开始（Windows）

1. 安装 Python 3.12，并确认 Windows 微信 4.x 已登录。
2. 在项目目录执行：

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item config.example.json config.json
.\.venv\Scripts\python.exe -m wechatauto.diagnose_keys
.\.venv\Scripts\python.exe scripts\wx_record.py --once --dry
```

3. 首轮只建基线。再次运行才会记录新消息：

```powershell
.\.venv\Scripts\python.exe scripts\wx_record.py --dry
.\.venv\Scripts\python.exe scripts\wx_queue_read.py --json
.\.venv\Scripts\python.exe scripts\wx_queue_read.py --ack
```

`config.json` 中的 `interval_seconds` 默认 30 秒。不要为追求“秒级”而高频轮询。

## 常用命令

```powershell
# 导出某时刻之后的新消息到 stdout
.\.venv\Scripts\python.exe scripts\wx_read_since.py "2026-01-01 09:00:00"

# 导出时间窗到 scripts/out/win.json
.\.venv\Scripts\python.exe scripts\wx_dump_window.py "2026-01-01 09:00:00" "2026-01-01 18:00:00"

# 最近 N 天导出到 scripts/exports/wx_recent.json
.\.venv\Scripts\python.exe scripts\wx_recent.py 3

# 最近会话概览
.\.venv\Scripts\python.exe scripts\wx_top.py
```

## GUI 发送（高风险，先自测）

只给“文件传输助手”发一条测试消息前，先确认目标、文字和账号均正确。`wx_open.ps1` 支持 `-NoSend` 只定位不发送；真实发送必须去掉 `-NoSend`。不要批量调用。

```powershell
$name = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes('文件传输助手'))
& .\scripts\wx_open.ps1 -NameB64 $name -Message '测试消息' -NoSend
```

`wx_gui_selftest.py` 会实际给文件传输助手发测试消息，并非纯只读自检。锁屏、微信更新或窗口遮挡都可能导致失败；预览不一致时必须视为“未确认”，不能盲目重发。

## 目录

- `scripts/`：可运行的通用 Python / PowerShell 源码。
- `skills/`：监测、发送与自动化选型的通用技能说明。
- `docs/`：安装、隐私、排障与清理报告。
- `STORE_LISTING.md`：可复用的上架文案。

## 许可证

本项目自有脚本与文档采用 MIT；第三方依赖不随包分发，详见 `NOTICE.md`。
