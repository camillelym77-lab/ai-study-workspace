# StudyPilot · 基于 Agent 的学习工作区

把课程资料、带引用问答、学习规划、测验和复习集中在同一个课程空间。匿名体验预置样例课程，可验证核心流程。

[English README](README.md) · [实拍截图 Gallery](README.md#screenshot-gallery) · [演示视频](docs/media/studypilot-walkthrough.mp4)

## 产品迭代

| 能力 | V1 | V2 |
| --- | --- | --- |
| 检索 | TF-IDF 和抽取型输出 | OCR、页级证据、向量、混合融合和重排 |
| 学习规划 | 传统规则 | LangGraph、真实模型工具调用、审批和中断恢复 |
| 学习反馈 | 课程摘要 | 测验记录、可核对掌握度、间隔复习和建议重规划 |
| 技术验证 | 本地原型 | 冻结评测、逐题报告、运行轨迹、PostgreSQL 集成测试 |

## 本地启动

需要 Python 3.12、Node.js 22 和 Tesseract。识别中文扫描件时安装 `chi_sim`，中英混排使用 `chi_sim+eng`。

```bash
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade "pip>=26.2,<27"
.venv/bin/python -m pip install -r backend/requirements.txt
npm --prefix web ci
./scripts/dev.sh
```

打开本地 3001 端口，通过 **Try the demo** 体验。默认使用本地检索。需要真实模型运行时，按 [.env.example](.env.example) 为 API 配置兼容模型端点。开发环境可使用 SQLite。

## 验证与部署

- [系统架构、RAG、Agent 工作流和数据库 ER 图](docs/system-architecture.md)
- [双语冻结评测与质量边界](docs/rag-case-study.md)
- [真实进程恢复与学习反馈闭环](docs/adaptive-acceptance.md)
- [逐功能验收矩阵](docs/release-acceptance.md)
- [部署与四档成本比较](docs/portfolio-deployment.md)
- [中英文简历项目描述](docs/resume.md)

当前云端生产联调待验证。双语验证集未达到 80% 正确拒答目标，90% 引用支持率待独立人工复核。
