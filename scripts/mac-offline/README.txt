StudyPilot V2 · macOS Apple Silicon 离线包

适配源提交 d48fb3846492db1128f590e7f3ad18971fbf3334 的 web/package-lock.json。
在 GitHub Actions 的 Apple Silicon 环境验证 Node 22.23.5 / npm 10.9.9。

1. 完整解压 StudyPilot-Mac-ARM64.tar.gz 到「下载」文件夹。
2. 在平时能运行 Node 的终端执行：

   bash "$HOME/Downloads/StudyPilot-Mac-ARM64/Start-StudyPilot.command"

脚本默认查找 ~/ai-study-workspace-v2-clean，再复用其 .venv 或 venv。
如果项目放在别处，可追加 --project "/你的项目路径"。
如果虚拟环境放在别处，可在命令前设置 STUDY_PYTHON=/绝对路径/bin/python。
脚本在应用就绪后打开 http://localhost:3001，按 Control+C 停止前后端。

首次运行执行 npm ci --offline，直接使用解压目录内的缓存。请保留该目录。
默认运行 SQLite、本地检索、出处摘录及规则规划，开放 Try the demo 匿名入口。
需要真实模型时，按原项目 .env.example 将模型参数导出到当前终端，再追加 --with-models。
脚本不会安装 Python 依赖或自动读取 .env，也不会启动独立模型服务。
TXT、普通 PDF 等均可体验。扫描件 OCR 仍取决于 Mac 上已有的 Tesseract 与语言包。
