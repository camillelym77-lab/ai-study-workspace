# StudyPilot 受保护 Preview 上手清单

GitHub 仓库使用 `camillelym77-lab/ai-study-workspace`，所有平台选 `feat/agentic-learning-workspace-v2`。V1 仍由 `main` 和既有 Streamlit 项目服务。先在各平台核实授权、区域和实际报价，再创建资源。本仓库配置不会自行开通云资源。

个人作品集优先评估单服务方案。它复用 Vercel Hobby、独立 Supabase Free 和 [`render.low-cost.yaml`](../render.low-cost.yaml)，由一个 Docker 服务启动 API 与 Worker。两进程仍使用独立的数据库角色和持久化队列。Starter 与按量模型都需要预算批准。定价、内存与冷启动的验收条件见[低成本部署](portfolio-deployment.md)。账号授权和秘密绑定完成后，可从已授权的执行环境完成迁移与联调，Mac 用户无需再安装开发依赖。

## 1. Supabase · studypilot-v2

1. 打开 [Supabase Dashboard](https://supabase.com/dashboard)，选 **New project**，名称填 **studypilot-v2**。选择靠近 API 的新加坡区域。生成项目数据库密码，在密码管理器保存。项目只用于 StudyPilot。
2. 点 **Connect**。迁移优先选择可达 IPv6 的 **Direct connection**，IPv4 主机选 **Session pooler**。运行时使用 **Session pooler** 的主机和端口，用户名分别填 `studypilot_app.<project-ref>`、`studypilot_worker.<project-ref>`，密码用下方脚本创建的角色密码。LangGraph checkpoint 初始化也需要 session 或 direct 连接。连接串加 `sslmode=require`，生产证书验证可用可信 CA 并改用 `verify-full`。
3. 浏览并核查下列 SQL。仅在这一个新库执行。数据库账户密码用 psql 的 `\password` 交互设置，避免写入 SQL 编辑器历史、环境文件或仓库。通过本机安全输入提供迁移连接串。
4. 打开 **Project Settings → Data API / API Keys**（新版界面可能分别展示），记录 Project URL 与 publishable 或 legacy anon key。私有 Storage 服务操作使用 legacy `service_role` JWT，Storage 网关和回归步骤按目前实现使用该格式。
5. 打开 **Authentication → URL Configuration**。**Site URL** 填已确认的固定受保护 Preview origin。**Redirect URLs** 加入同一 origin 的 `/?auth=confirmed` 完整 URL。勿用 `*.vercel.app`。保持邮件确认；验证邮件要回到 Preview，再用邮箱密码登录。若内建邮件只允许团队邮箱，先用有权收信的团队测试账号，外部测试前按实际需要配置 SMTP。
6. 打开 **Storage → Buckets**，确认 **study-assets** 标为 Private。用两个账号在同一 Preview 验证：A 上传带授权的样例，B 读取同一课程或文件得到 404，匿名 Storage URL 无法读取，A 可通过自己的会话读取。

| 项目 | 实际配置 |
| --- | --- |
| 项目名称 | `studypilot-v2` |
| GitHub/分支、Root、Build、Start、Dockerfile | Supabase 不构建仓库。应用迁移从上述 V2 分支的根目录运行 |
| 公开可标识值 | Project URL → `SUPABASE_URL`；bucket 名 → `SUPABASE_STORAGE_BUCKET=study-assets`；publishable/anon key → `SUPABASE_ANON_KEY`（当前只放 API） |
| 敏感值 | 迁移连接串 → `STUDY_MIGRATION_DATABASE_URL`；应用登录连接串 → API 的 `DATABASE_URL`；worker 连接串 → worker 的 `DATABASE_URL`；legacy service role → `SUPABASE_SERVICE_ROLE_KEY` |
| 套餐 | Free 先做短期验证。正式演示需持续在线、可备份时再批准 Pro。暂按约 $25/月估算，实际以 Dashboard 为准。 |

### 数据库迁移顺序

迁移账号创建或更新 schema 和 checkpoint 表。应用和 worker 分别使用 `studypilot_app`、`studypilot_worker`，均不得是对象所有者、superuser 或 `BYPASSRLS`。本机准备 `psql` 和 Python 3.12，给独立虚拟环境安装 `backend/requirements.txt`。Supabase 安装的 pgvector 可能位于 `extensions`，连接须能查找 `public, extensions`。本仓库的 `vector` 不绑定固定长度，服务启动时要求配置 `STUDY_EMBEDDING_DIMENSIONS=768`，每次入库和查询都校验模型输出，SQL 距离计算只使用同维度向量。更换模型要重建向量。

```bash
# 在仓库根目录。通过安全输入在当前终端绑定迁移连接串。
psql "$STUDY_MIGRATION_DATABASE_URL" -v ON_ERROR_STOP=1 -f deploy/supabase/0001_runtime_roles.sql
psql "$STUDY_MIGRATION_DATABASE_URL"
# 在 psql 内输入：\password studypilot_app、\password studypilot_worker、\q
STUDY_AUTO_MIGRATE=0 PYTHONPATH=backend python -m study.db
psql "$STUDY_MIGRATION_DATABASE_URL" -v ON_ERROR_STOP=1 -f backend/migrations/runtime_grants.example
psql "$STUDY_MIGRATION_DATABASE_URL" -v ON_ERROR_STOP=1 -f deploy/supabase/0002_private_access.sql
```

角色脚本创建两个无高权限的登录身份。应用迁移初始化表、RLS、pgvector、jobs 和 checkpoint。授权脚本确保两个运行身份各自拥有必需权限；后续 SQL 仅撤销 StudyPilot 的 Data API 默认权限并创建私有桶。脚本若检测到已公开的同名桶或预置对象策略会回滚并要求人工核查。在空的新项目试跑，截图或导出结果时避免带连接串。演示种子由每一份独立的匿名会话调用 `POST /api/session/demo` 生成，包含四份作者样例文档，无需手工向表写入数据。

## 2. 真实模型 · HTTPS 服务

本地验证用两个 **llama.cpp b13083** CPU 进程，Qwen3 0.6B Q4_0 和 Nomic Embed Text v1.5 768 维。权重与服务没有内置到 FastAPI / Worker；每个 Render 容器的 localhost 只指它自身，不能访问现有云工作区。生产启动拒绝回环地址、非 HTTPS 推理端点、内嵌凭据与缺少 Embedding 专用密钥的分离端点。

**复用已验证模型。** 在你授权的独立 x86_64 Linux 主机，通过 [deploy/inference](../deploy/inference/) 的 Compose 运行两份只在容器网络内监听的 llama.cpp 服务，Caddy 用你控制的 DNS 域名终结 TLS。该方案保留同一模型、量化、Embedding 维度、OpenAI 兼容客户端以及工具调用和 JSON Schema 输出。可替换为你已有的等价 HTTPS 服务；替换模型或量化后必须重跑评测。

| 项目 | 自托管设置 |
| --- | --- |
| 示例托管 | [DigitalOcean](https://cloud.digitalocean.com/) → **Create → Droplets** → Ubuntu LTS x86_64，建议新加坡、4 vCPU/8 GB 内存、独立主机。创建前核价并单独授权 |
| 来源与目录 | 同一 GitHub 仓库与分支，目录 `deploy/inference` |
| Runtime、Build、Start | Docker Compose。构建文件 `deploy/inference/Dockerfile`，执行 `docker compose build`，启动 `docker compose up -d` |
| 公开配置 | `MODEL_DOMAIN` 是指向该主机的推理专用 DNS 名；模型别名 `qwen3-0.6b-q4` 和 `nomic-embed-text-v1.5` |
| 敏感配置 | 随机独立令牌写入主机 `secrets/chat.key` 和 `secrets/embedding.key`，不提交。Render 中分别绑定 `OPENAI_API_KEY`、`STUDY_EMBEDDING_API_KEY` |
| API bases | `STUDY_MODEL_BASE_URL=https://<模型域名>/chat/v1`；`STUDY_EMBEDDING_BASE_URL=https://<模型域名>/embed/v1` |
| 健康与套餐 | 对 HTTPS 路径进行经授权的真实 chat 和 Embedding 请求；未授权请求应失败。主机预算约 $35–60/月，另计流量、域名，无按 Token 的账单。确认权重许可和实际主机费用后再创建。 |

在该主机安装 Docker 后，先在 `deploy/inference` 运行 `python3 fetch_weights.py`。脚本按已验证 SHA-256 校验两份公开 OCI 权重，不需要个人 Docker Hub 令牌。创建上述两个密钥文件，访问权限 0400，文件所有者需与镜像运行账号 UID 65534 一致。目录 `models/` 和 `secrets/` 已忽略。仅对外开放网关的 80 / 443，设置 DNS 后确认有效证书，模型进程两个端口均不发布。先检查 `/embed/v1/embeddings` 真的返回 768 维，`/chat/v1/chat/completions` 真的支持 `response_format=json_schema` 和工具调用。向 Render 只转交 URL、别名和专属密钥。

## 3. Render · studypilot / studypilot-api / studypilot-worker

1. 打开 [Render Dashboard](https://dashboard.render.com/)，选择 **New → Project** 创建 **studypilot** 并建立 Preview/Staging 环境。授权 Render GitHub App 读取本仓库与开发分支。
2. 在 Preview 环境点 **New → Blueprint**，选仓库和 V2 分支，核查根目录的 [render.yaml](../render.yaml)。它明确选用了付费 Standard 实例，**看到计划与费用前不要点 Apply**。如 Blueprint 创建到错误的环境，回退并选手工创建 **New → Web Service** 和 **New → Background Worker**。两者均用 Docker。
3. 先准备 worker，确认日志持续运行且不暴露密钥。再检查 API `/api/ready`。此探针只检查迁移、PG 和 worker 心跳，不向模型端点发付费请求。初次部署时 worker 未启动，API 准备检查会返回 503，属于预期。正式模型验收用样例和受控频率单独运行。

| 字段 | API | Worker |
| --- | --- | --- |
| Name | `studypilot-api` | `studypilot-worker` |
| Repo / Branch | `camillelym77-lab/ai-study-workspace` / `feat/agentic-learning-workspace-v2` | 同 API |
| Root / Context / Runtime | 留空或仓库根目录 / `.` / Docker | 同 API |
| Build / Dockerfile | Render 自动 Docker build / `./backend/Dockerfile` | 同 API |
| Start / Docker Command | Dockerfile 默认 `python -m uvicorn study.api:app --host 0.0.0.0 --port 7861` | `python -m study.indexing` |
| Health | `GET /api/ready`，进程检查另有 `/api/health` | 无 HTTP health path，worker 写入心跳，API readiness 读取 |
| 套餐 | Standard 约 $25/月 | Standard 约 $25/月；付费 worker 无 free 对应项。先核价，规格待压测 |

**两服务都配。** 运行开关、模型标识和 768 维、池大小、bucket 在 Blueprint 有默认值。按上两节给环境提供 `DATABASE_URL`、`SUPABASE_URL`、`SUPABASE_SERVICE_ROLE_KEY`、`OPENAI_API_KEY`、`STUDY_MODEL_BASE_URL`、`STUDY_EMBEDDING_BASE_URL`、`STUDY_EMBEDDING_API_KEY`。从 GitHub 复制实际完整 commit 到 `STUDY_RELEASE_SHA`。不要把迁移服务账号的 URL 放给任何运行服务。API 独有 `SUPABASE_ANON_KEY`、`STUDY_WEB_ORIGINS`、`STUDY_AUTH_REDIRECT_URL`、`STUDY_PREVIEW_PROXY_KEY`。后三者中，前两个为真实的固定 Preview origin 与确认跳转 URL，最后一个用独立随机值作为 Vercel 到 Render 的私有密钥。固定 Preview alias 确认前可以完成资产和后端准备，启用受保护 Preview 时正向填写两个 origin 设置。

**PG 池和重启。** 每个进程一个 4 连接上限的应用池，LangGraph saver 另外打开短连接。使用 Supabase 的 session 模式，检查 Dashboard 连接数与 API 峰值。worker 分开消费索引队列与评测队列，长评测期间仍可处理上传。worker 中断后，索引租约最长 5 分钟，评测租约最长 45 分钟；租约到期可被另一进程领取。检查旧 worker 已终止、恢复后的租约变更和最终只见一份结果。受保护的 Preview 下，直接访问 Render 数据 API 无共享密钥应得到 403。

## 4. Vercel · studypilot-web

1. 打开 [Vercel Dashboard](https://vercel.com/dashboard)，点击 **Add New → Project → Import Git Repository**。只向 Vercel GitHub App 授权此仓库。
2. 项目命名 **studypilot-web**，Framework 选 **Next.js**，Root Directory 选 **web**。Install `npm ci`，Build `npm run build`。托管模式无 Start Command 和 Dockerfile；本机等价命令是 `npm run start`。检查 Node.js 22 或平台支持的更新版本。
3. **Settings → Deployment Protection** 为 Preview 启用 Vercel Authentication。用固定 Preview alias 或实际锁定的 HTTPS origin，记入 Supabase 与 Render 配置。Git Import 可能触发默认分支的首次 Production 构建。若导入页无法选择 Preview 且无法先启用保护，先创建空项目并打开保护，再关联源码或从 V2 checkout 手动上传 Preview。不要将 V2 分支设为 Production Branch，也不要 Promote 到 Production。
4. **Settings → Environment Variables** 的 Preview 范围添加 `STUDY_API_ORIGIN`（Render HTTPS origin，无路径，不是密钥）与 `STUDY_PREVIEW_PROXY_KEY`（敏感，仅服务器，与 Render API 同值）。Next.js 代理会覆盖而非接受浏览器传入的同名密钥头。勿添加 `NEXT_PUBLIC_` 前缀。接着在 **Deployments** 选 V2 commit 创建 Preview，核对源码 SHA。
5. 验证未登录无法打开 Preview、团队成员可打开；加载 `/showcase` 和匿名演示。Next 网关上的 `/api/ready` 应成功，浏览器 DevTools 不应看到共享密钥；直接请求 Render 数据接口是 403。重点检查登录 cookie、文件上传与 Vercel 请求大小/时长限制。当前本地 API 单文件上限 12 MiB，平台可能有更低限制，先用低于 4 MiB 的样例验收，超限行为要在 Preview 实测。

Vercel 构建会在浏览器把单次上传的文件总量限制为 4 MiB，为平台请求体及表单开销预留空间。需要上传多份较小 PDF 时分批发送。对已上传的 PDF，在 Knowledge base 点击 **Reindex PDF**，待状态恢复为 **indexed** 后重新提问。原始文件仍可下载。

Hobby 可用于符合 Vercel 条款的个人非商业作品，预期 $0；团队访问或额外保护功能视实际账户，Pro 先按 $20/月估算。Supabase Free + Render 两个 Standard + 推理主机的初期预算约 **$85–110/月**，加 Supabase Pro 和 Vercel Pro 后约 **$130–155/月**。这些是预留预算，税费、域名、出网和超量另计；本次云执行器无法访问实时 Render 报价，购买前按各平台界面确认。 [Vercel 定价](https://vercel.com/pricing) · [Render 定价](https://render.com/pricing) · [Supabase 定价](https://supabase.com/pricing)

## 5. 发布门槛和回滚

- 核对 Vercel、Render 服务显示同一个开发分支和提交。GitHub 已有远端分支，但授权 Vercel/Render App 之前无法证明这两个 App 能读取。对两服务分别强制重启，验证队列恢复、登录、Memory、跨租户、审批、真实 RAG 和 Agent，执行独立留出题并录制经过审核的线上演示。
- 在批准一次小规模模型调用后，从受保护的 HTTPS 前端运行以下验收脚本。受保护环境可在执行环境绑定该 Vercel 项目的 `STUDY_VERCEL_AUTOMATION_BYPASS`，脚本只把该凭据发给目标 Vercel origin。脚本通过两个匿名会话验证试听入口、越权隔离、合成 PDF 引用、真实工具调用、审批、学习反馈、Memory、评测记录和 Trace。录取的实时用户问答使用模型，匿名 Evaluation Lab 使用本地策略。付费的 Provider Benchmark 需要登录，另按小样本验证。

```bash
PYTHONPATH=backend python scripts/preview_smoke.py \
  --origin "$STUDY_PREVIEW_ORIGIN" \
  --embedding-model "$STUDY_EMBEDDING_MODEL" \
  --output /tmp/studypilot-preview-smoke.json
```

- 在 Preview 通过后，将最终 HTTPS origin 加入 Render 与 Supabase 的允许范围。公开发布须使用独立的 V2 Vercel 生产路由，保持 `STUDY_PREVIEW_PROXY_KEY`、按匿名会话的限额和住在 Supabase 的数据隔离。先确认发布授权，再从该生产 origin 重跑上面的验收，确保不用 Vercel 绕过凭据就能打开 **Try the demo**。
- 回滚先在 Vercel 重新部署上一受保护 Preview，在 Render 回到上一可用镜像并停止新版本 worker。核查旧版本兼容当前 schema。保存队列和备份。涉及降级迁移、删除数据或公开发布时另行审批。
