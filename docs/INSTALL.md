# 安装与验证

1. 仅支持 Windows；准备 Python 3.12 和已登录的微信 PC 4.x。
2. 在独立虚拟环境安装 `requirements.txt`，不要修改系统 Python。
3. 复制 `config.example.json` 为 `config.json`。默认 `channel=log`，不会向外推送。
4. 运行 `python -m wechatauto.diagnose_keys`，以实际密钥校验结果判断当前微信版本是否受支持。
5. 先执行 `wx_record.py --once --dry` 建基线，再启动常驻记录。
6. 如需开机启动，由使用者自行选择启动文件夹或计划任务；不要把真实状态目录提交到 Git。
7. GUI 发送先 `-NoSend` 检查精确联系人，再仅向文件传输助手做一次人工确认的自测。

不同微信版本可能改变控件类名、数据库结构或密钥路线。诊断失败时停止，不要反复尝试发送。
