#!/bin/bash
set -euo pipefail

say() { printf '%s\n' "$*"; }
fail() { printf 'StudyPilot: %s\n' "$*" >&2; exit 1; }

bundle_dir="$(cd "$(dirname "$0")" && pwd)"
install_only=0
with_models=0
project="${STUDY_PROJECT_DIR:-$HOME/ai-study-workspace-v2-clean}"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --project) [[ $# -ge 2 ]] || fail "给 --project 指定项目路径。"; project="$2"; shift 2 ;;
    --install-only) install_only=1; shift ;;
    --with-models) with_models=1; shift ;;
    *) fail "用法: $0 [--project 目录] [--install-only] [--with-models]" ;;
  esac
done

command -v node >/dev/null 2>&1 || fail "当前终端找不到 Node.js 22。请从你平时运行 node 的终端执行脚本。"
command -v npm >/dev/null 2>&1 || fail "当前终端找不到 npm。"
[[ "$(node -p 'process.platform + "/" + process.arch + "/" + process.versions.node.split(".")[0]')" == "darwin/arm64/22" ]] ||
  fail "此包需要 macOS 上原生 ARM64 的 Node.js 22。"
[[ -d "$project/web" && -d "$project/backend/study" ]] || fail "找不到项目 $project。可传入 --project 你的项目目录。"
project="$(cd "$project" && pwd)"
cache="$bundle_dir/npm-cache"
[[ -d "$cache/_cacache" && -r "$bundle_dir/package-lock.sha256" ]] || fail "请先完整解压下载包。"
checksum="$(awk 'NR==1 { print $1 }' "$bundle_dir/package-lock.sha256")"
actual="$(shasum -a 256 "$project/web/package-lock.json" | awk '{ print $1 }')"
[[ "$checksum" == "$actual" ]] || fail "项目的 web/package-lock.json 与离线包不匹配。"
native="$project/web/node_modules/@next/swc-darwin-arm64/next-swc.darwin-arm64.node"
stamp="$project/web/node_modules/.studypilot-offline-lock"
next_cli="$project/web/node_modules/next/dist/bin/next"

if [[ ! -f "$stamp" || "$(cat "$stamp")" != "$checksum" || ! -f "$native" || ! -f "$next_cli" ]]; then
  say "从离线缓存安装前端依赖…"
  (
    cd "$project/web"
    npm ci --offline --cache "$cache" --registry=https://registry.npmjs.org/ \
      --userconfig "$bundle_dir/npm-user.conf" --globalconfig "$bundle_dir/npm-global.conf" --no-audit --no-fund \
      --include=dev --include=optional
  )
  [[ -f "$native" && -f "$next_cli" ]] || fail "缺少 Mac ARM64 的 Next.js 原生运行文件。"
  printf '%s\n' "$checksum" > "$stamp"
else
  say "前端依赖与此离线包一致。"
fi
[[ "$install_only" == 0 ]] || exit 0

study_python="${STUDY_PYTHON:-}"
if [[ -z "$study_python" ]]; then
  for candidate in "$project/.venv/bin/python" "$project/venv/bin/python"; do
    if [[ -x "$candidate" ]]; then study_python="$candidate"; break; fi
  done
fi
[[ -n "$study_python" && -x "$study_python" ]] ||
  fail "找不到现有 Python 虚拟环境。用 STUDY_PYTHON=/绝对路径/bin/python 指定已安装依赖的解释器。"

export PYTHONPATH="$project/backend"
export NEXT_TELEMETRY_DISABLED=1
export DATABASE_URL= SUPABASE_URL= SUPABASE_ANON_KEY= SUPABASE_SERVICE_ROLE_KEY=
export STUDY_REQUIRE_DEPLOYMENT_CONFIG=0 STUDY_READINESS_WORKER=0 STUDY_ASYNC_INGEST=0
export STUDY_PREVIEW_PROXY_KEY= STUDY_SECURE_COOKIES=0 STUDY_LOCAL_ACCOUNTS=1 STUDY_DEMO_ENABLED=1
export STUDY_WEB_ORIGINS=http://localhost:3001,http://127.0.0.1:3001
export STUDY_API_ORIGIN=http://127.0.0.1:7861
export STUDY_PROVIDER_DAILY_CALLS=0
if [[ "$with_models" == 0 ]]; then
  unset OPENAI_API_KEY STUDY_EMBEDDING_API_KEY
  say "模式：本地检索和规则规划。"
else
  [[ -n "${OPENAI_API_KEY:-}" ]] || fail "--with-models 需要在终端预先配置模型环境变量与 API Key。"
  say "模式：使用终端已配置的模型服务。"
fi

cd "$project"
"$study_python" - <<'PY'
import socket
import sys

if sys.version_info[:2] != (3, 12):
    raise SystemExit("StudyPilot 需要已有的 Python 3.12 虚拟环境。")
try:
    import uvicorn
    import study.api
except ImportError as error:
    raise SystemExit(f"此 Python 环境缺少后端依赖，请指定已经装好依赖的虚拟环境。详情: {error}")
for port in (7861, 3001):
    with socket.socket() as listener:
        try:
            listener.bind(("127.0.0.1", port))
        except OSError:
            raise SystemExit(f"本机端口 {port} 已被占用。停止先前的 StudyPilot 实例后重试。")
PY

api_pid=""
web_pid=""
cleanup() {
  [[ -z "$web_pid" ]] || kill "$web_pid" 2>/dev/null || true
  [[ -z "$api_pid" ]] || kill "$api_pid" 2>/dev/null || true
  wait 2>/dev/null || true
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

"$study_python" -m uvicorn study.api:app --host 127.0.0.1 --port 7861 &
api_pid=$!
node "$next_cli" dev "$project/web" --hostname 127.0.0.1 --port 3001 &
web_pid=$!

for ((attempt=0; attempt<60; attempt++)); do
  kill -0 "$api_pid" 2>/dev/null || fail "后端启动失败，请查看终端上方的输出。"
  kill -0 "$web_pid" 2>/dev/null || fail "前端启动失败，请查看终端上方的输出。"
  if curl --noproxy '*' --silent --fail --max-time 3 http://127.0.0.1:3001/api/ready >/dev/null 2>&1; then
    say "StudyPilot 已就绪：http://localhost:3001"
    if [[ "${STUDY_NO_OPEN:-0}" != 1 ]]; then
      open http://localhost:3001 || true
    fi
    wait "$web_pid"
    exit
  fi
  sleep 1
done
fail "前端未能连接到后端，请查看终端上方的启动输出。"
