---
name: wechat-gui-send
description: 在 Windows 微信 PC 4.x 上通过 UI Automation 或坐标/剪贴板发送用户明确指定的一条文本。用户明确要求发微信给指定联系人时使用。
metadata:
  today:
    layer: workflow
    risk: high
    mutatesState: true
    version: 1.0.0-clean
---

# 微信 GUI 单条发送

脚本：`scripts/wx_open.ps1`。默认 UIA 免输入通道，`-ForceInput` 才回退坐标与剪贴板。

- 每次发送前必须确认接收人、原文和账号；每次只发一条，不群发、不批量、不自动回复。
- 先用 `-NoSend` 定位；联系人必须精确匹配且候选唯一，标题不符即停止。
- 优先向“文件传输助手”自测。失败不自动重试，先人工确认是否实际发出。
- 结果只认会话预览或数据库读回；取不到一致证据就报告“未确认”。
- 锁屏、窗口遮挡、DPI 和微信升级均可能改变行为。不要承诺后台发送可靠或账号无风控。
- 文件发送辅助脚本默认只粘贴；只有用户明确授权后才使用 `--send`。
