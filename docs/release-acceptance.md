# StudyPilot V2 验收矩阵

标记对应六种状态。**1 真模型验证**、**2 自动化验证**、**3 已实现待验证**、**4 部分实现**、**5 尚未实现**、**6 已知缺陷**。真模型指本地 llama.cpp 的 Qwen3/Nomic 实测。平台目标中的 Supabase、Render、Vercel 要在授权后的 Preview 上单独验收。

| 功能 | 状态 | 证据、影响及下一道验收 |
| --- | --- | --- |
| Knowledge Hub · 文档、中文 OCR、分块和定位 | 2 | 实测中文图片、中英混排、多页扫描 PDF、页码保留和部分失败。重试保留未变化段落的引用标识；大批量真实文档与表格版式保真度待验证。 [测试](../backend/tests/test_bilingual.py) |
| Knowledge Hub · Embedding、索引状态、重试 | 1、2 | Nomic 768 维写入本地 PostgreSQL/pgvector；索引 worker 写入状态并支持锁和租约；界面有处理状态及重试按钮。云端私有文件端到端传输仍待 Preview。 |
| RAG · Semantic、Hybrid、Reranking、Citation | 1、2 | 真实 Dense/Nomic、RRF、加权重排与来源引用均实际运行，重排使用加权实现。查看 [前后复现](../evaluation/rag-refusal-regression.json)。 |
| RAG · Query Rewrite、连续问答 | 1、2、4 | 助手持久化课程会话，生成接收改写后的追问和前文。复测基于局部样例验证代词回指和主题切换。更长对话、改写保真度和跨语言回归仍待验收。 [真模型多轮回归](../evaluation/rag-followup-regression.json) |
| RAG · 证据拒答 | 1、2、6 | 新冻结验证集上 Hybrid + Reranking 正确拒答 2/3，误拒答 2/5。80% 正确拒答目标未达标，90% 人工核查引用支持率待独立复核。两个运行的逐题失败与 Token 均保留。 [案例研究](rag-case-study.md) |
| Agent · 真实 Tool Calling、计划与约束 | 1、2 | 本地真实模型发出检索工具调用，督查证据与计划合法性；16 个 Agent 自动化场景覆盖空输入、边界、超时窗、初始未审批、同意/拒绝、修改越界、并发草案失效和恢复。见 [场景测试](../backend/tests/test_release_contract.py)。 |
| Agent · 中英文日期、时区、缺失与冲突 | 1、2 | 截止日、考试、起始日、时长有原文依据。Qwen 生成可编辑的优先级建议。模糊日期须确认。通过 4 个真实模型配置回归及 11 个日期自动化案例。 [验证记录](../evaluation/agent-milestone-a.json) |
| Agent · 审批、Checkpoint、后台重启恢复 | 1、2 | 在两次真实进程中断后，后台恢复原 Run 和已保存审批。已落盘检索执行一次，相同审批只保存一次。未落盘的节点可能重试。 [恢复证据](../evaluation/agent-auto-recovery.json) |
| Memory · 短期、长期、用户画像、查看改删 | 2、4 | 可删除指定对话轮次及后续关联轮次，或选择清理画像、对话、练习、计划记录。按范围清除可恢复 checkpoint、规划副本和对应 Trace。保留批准任务的范围有明确提示。外部备份和已导出文件的擦除仍未覆盖。 |
| Adaptive · 测验、错题、掌握度、间隔复习及重排 | 1、2 | 答题事件更新实测正确率和复习间隔，逾期、掌握度变化、学习约束变化和新资料可触发建议。事件可去重，草案展示影响，审批后才应用。 [真实反馈闭环](../evaluation/agent-adaptive.json) |
| Evaluation · TF-IDF、Dense、Hybrid、Hybrid + Reranking | 1、2、4 | 四种策略均实际执行。30 道开发题加 8 道独立留出题，含 12 道不可回答题。样例和文档级参考标签本轮编写，仍待人工独立复标。[版本数据](../evaluation/rag-v2.json) · [38 题离线结果](../evaluation/local-v2-result.json) · [8 题真模型留出结果](../evaluation/real-model-holdout.json) |
| Evaluation · Generation、Agent、Latency、Cost | 1、2、4 | 单题逐项报告区分提取、生成、拒答；有人工分级、Token、p95 和可配置估算成本。Agent 自动化守住约束和审批；尚缺更大的真实模型任务成功率基线，CPU 本地推理无按 Token 账单。 |
| Observability · 模型、工具、审批、Token、时延、错误 | 1、2、4 | 有真实调用记录与脱敏的输入摘要，保留审批、LLM/Embedding 调用计数和延迟，异常和 fallback 可查。重试状态可通过 jobs 查看，未接入云监控告警或跨平台日志聚合。 |
| Production · 认证、隔离、RLS、Storage、限流 | 2、3 | 本地 PostgreSQL 角色测试验证跨用户隔离，匿名会话单独限额，应用会话 SameSite/部署用 Secure；Next → API 使用专有网关密钥，原始 API 数据路径绕过网关时为 403。真实 Supabase Auth 邮件、RLS 与私有 Storage 仍待部署确认。 |
| Production · 作业恢复、容量和 Preview | 2、3、5 | 本地验证索引租约、Worker 环境失败传播及重启后索引保留。Provider 请求由 PostgreSQL 原子限额控制。Starter 实际容量、云端 Auth/Storage、休眠与 Preview 防护仍待验证。正式公开 URL 需额外授权。 [低成本部署](portfolio-deployment.md) |
| Portfolio · 学习体验、Technical Showcase、匿名演示、英文介绍 | 2 | 浏览器回归包含匿名入场、带来源问答、审批、规划日期歧义、记忆清理、评测与无需注册的技术展示。更新了 [产品截图 Gallery](../README.md#screenshot-gallery)。公开版本尚待平台配置与单独授权。 |

## RAG 误拒答排查

原始 [三题真模型报告](local-provider-evaluation.json) 记录了三种模型策略均拒答引文题。修复前再次用相同的样例资料和真实模型复现，三个策略的首个 passage 都是 `Retrieval & Grounding.txt`。单轮输入未触发历史改写，Embedding、融合以及重排都保留了正确来源；本地配置把排名第 1 的段落送入模型。Dense 的拒答出现在 `Grounded generation`，其余两种在这次重跑答对。因此不能将之前三种策略的错误都归结为同一个判定分支。可复现的失效点是让自由生成负责已经能逐字检索到的引文。

现在明确的逐字引用请求从召回段落中挑选词项匹配且有足够覆盖的原句。返回时保留原文、段落和引用，标记 `extractive`。事实型问答继续经过 LLM 生成和证据复核。修复后四种策略都正确返回引文，同时都拒绝两项资料外请求，其中一道保留了「混合检索保证完美召回」的表面词项关联。报告保存实际 Top-K、分数、答案和步骤状态。该规则仍不是任意 paraphrase 的语义蕴含证明。

38 题的离线检索比较中，开发题 Recall@5 为 95.45%，四种策略相同；开发集拒答正确率为 50%，八道独立题中本地 latent-vector 三种策略正确拒绝 3/4，TF-IDF 正确拒绝 4/4。不要用这组小型作者样例预测公开环境表现。上线前必须按确认的模型、真实资料和一组新的不可回答题复测。 [本地比较报告](../evaluation/local-v2-result.json)

Qwen/Nomic 独立留出集包含四道有据题和四道资料外题。Dense、Hybrid、Hybrid + Reranking 各生成四个回答并正确拒答四次。三种策略的客户端单题 p95 分别为 1.87 秒、1.39 秒与 1.14 秒，TF-IDF 以引用摘录回答四题并拒答四题。这八题的文档级 Recall@5 均为 100%。没有逐条人工事实评分，报告保留了原答可供复核。CPU 请求为本地调用，实际按 Token 账单不适用。 [真模型留出报告](../evaluation/real-model-holdout.json)

30 题真模型开发评测使用最多五个段落，三种模型策略的文档级 Recall@5 为 100%，有据题均作答。资料外题的拒答率为 Dense 6/8、Hybrid 5/8、Hybrid + Reranking 6/8。模型曾给虚构学员生成没有出处的 85 或 95 分。加入引用数值校验后，三策略均拒绝该题，同时均能从新增的样例文档正确回答「1,200 次」。上述全量指标来自数值修复前，修复后验证了这两道定向题。未经支持的非数值断言仍是已知缺陷，报价、成绩、性能等重要声明均需在正式发布前抽检。 [30 题真模型开发报告](../evaluation/real-model-development.json) · [数值定向修复](../evaluation/rag-numeric-regression.json)

多轮真模型回归中，分块追问已召回正确资料，初次回答却误答同一段落中的混合检索。修复将改写后的问题、原追问和上一轮信息传入生成阶段。相同追问正确引用并解释了分块重叠留住上下文，切换到审批主题也返回了正确资料。 [多轮前后结果](../evaluation/rag-followup-regression.json)

## 上线证据边界

本轮通过 PostgreSQL/pgvector 和实际中文 OCR 在内的 64 项后端测试，以及 4 项生产构建 Chromium 回归。两次真实 API 进程中断由后台恢复。本地容器验证同实例 API/Worker、健康检查、索引和进程故障传播。Supabase 的托管 Auth、私有桶及外部模型适配仍需在受保护 Preview 验证。 [本阶段验收](adaptive-acceptance.md)

Git 安全检查覆盖本分支相对 `main` 的待公开提交版本、评测报告及截图 OCR，并验证 `.env`、`.env.production`、`web/.env.local` 受到忽略规则保护。评测文件保留作者样例问答与运行证据，服务端凭据通过独立渠道设置。GitHub 已能从分支读取源码。Vercel 和 Render 的 GitHub App 授权、Supabase 项目、模型 HTTPS 服务及密钥到位后可开始真实 Preview 验收。 [配置清单](cloud-preview.md)
