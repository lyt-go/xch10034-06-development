#!/usr/bin/env bash
# 在专用干净库上启动后端，依次跑凭证批准单端到端与并发压力测试，结束后停服。
# 两个套件各自使用独立的全新 sqlite 库，避免业务数据互相影响初始台账断言。
set -euo pipefail

cd "$(dirname "$0")/.."
PORT="${PORT:-8020}"
SVPID=""

wait_port_free() {
  for _ in $(seq 1 40); do
    if ! curl -fsS "http://127.0.0.1:${PORT}/api/health" >/dev/null 2>&1; then
      return 0
    fi
    sleep 0.25
  done
  echo "端口 ${PORT} 一直被占用，无法启动干净测试服务" >&2
  return 1
}

start_server() {
  local db="$1"
  wait_port_free
  rm -f "$db"
  WORKBENCH_DB="$db" .venv/bin/uvicorn app.main:app \
    --host 127.0.0.1 --port "$PORT" >/tmp/voucher_test_server.log 2>&1 &
  SVPID=$!
  for _ in $(seq 1 40); do
    if curl -fsS "http://127.0.0.1:${PORT}/api/health" >/dev/null 2>&1; then return 0; fi
    if ! kill -0 "$SVPID" 2>/dev/null; then
      echo "测试服务进程提前退出：" >&2
      cat /tmp/voucher_test_server.log >&2
      return 1
    fi
    sleep 0.25
  done
  echo "测试服务健康检查超时：" >&2
  cat /tmp/voucher_test_server.log >&2
  return 1
}

stop_server() {
  if [ -n "${SVPID:-}" ]; then
    kill "$SVPID" 2>/dev/null || true
    wait "$SVPID" 2>/dev/null || true
    SVPID=""
  fi
}
trap stop_server EXIT

start_server "/tmp/voucher_flow_$$.sqlite3"
.venv/bin/python -I tests/test_voucher_flow.py "http://127.0.0.1:${PORT}"
stop_server

start_server "/tmp/voucher_concurrency_$$.sqlite3"
.venv/bin/python -I tests/test_voucher_concurrency.py "http://127.0.0.1:${PORT}"
echo "凭证本库位领用批准单测试全部通过"
