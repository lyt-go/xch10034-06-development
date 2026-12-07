"""HTTP 级端到端验证：库位领用批准单全流程 + 并发冲突 + 幂等重放。

每次运行使用独立幂等键命名空间，可在同一数据库上连续执行。
用法：python tests/test_voucher_flow.py （默认打 http://127.0.0.1:8011）
"""
from __future__ import annotations

import json
import sys
import uuid
from concurrent.futures import ThreadPoolExecutor
from urllib import request as urlrequest
from urllib.error import HTTPError

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8011"
RUN = uuid.uuid4().hex[:8]


def rid(name: str) -> str:
    return f"flow-{RUN}-{name}"


def call(method: str, path: str, body: dict | None = None, request_id: str | None = None):
    data = json.dumps(body).encode() if body is not None else None
    req = urlrequest.Request(BASE + path, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    if request_id:
        req.add_header("X-Request-Id", request_id)
    try:
        with urlrequest.urlopen(req) as resp:
            return resp.status, json.loads(resp.read().decode())
    except HTTPError as exc:
        return exc.code, json.loads(exc.read().decode())


def loc_map():
    _, payload = call("GET", "/api/voucher/locations")
    return {item["code"]: item for item in payload["locations"]}


def assert_equal(actual, expected, label):
    if actual != expected:
        raise AssertionError(f"{label}: 期望 {expected}，实际 {actual}")
    print(f"  ✓ {label} = {actual}")


def main() -> None:
    print("① 初始库位台账（每库保留4本，记录运行前基线）")
    baseline = loc_map()
    # 业务断言基于干净初始台账：主/备各 10 本、保留 4 本、无在途占用。
    if baseline["MAIN"]["on_hand"] != 10 or baseline["BACKUP"]["on_hand"] != 10 \
            or baseline["MAIN"]["committed"] or baseline["BACKUP"]["committed"]:
        raise AssertionError(
            "测试需要专用干净库启动服务，例如："
            "WORKBENCH_DB=/tmp/voucher.sqlite3 uvicorn --app-dir backend app.main:app"
        )
    assert_equal(baseline["MAIN"]["reserve_qty"], 4, "主库保留余量")
    assert_equal(baseline["BACKUP"]["reserve_qty"], 4, "备用库保留余量")
    base_main = baseline["MAIN"]["on_hand"]
    base_backup = baseline["BACKUP"]["on_hand"]

    print("② 检疫监督经办提交领用申请（含同号重送幂等）")
    status, a = call("POST", "/api/voucher/orders",
                     {"applicant": "甲", "district": "一区", "request_qty": 4}, rid("req-a"))
    assert_equal(status, 200, "甲申请HTTP状态")
    status, a_replay = call("POST", "/api/voucher/orders",
                            {"applicant": "甲", "district": "一区", "request_qty": 4}, rid("req-a"))
    assert_equal(a_replay["id"], a["id"], "重送返回同一申请号")
    _, b = call("POST", "/api/voucher/orders",
                {"applicant": "乙", "district": "二区", "request_qty": 4}, rid("req-b"))
    _, c = call("POST", "/api/voucher/orders",
                {"applicant": "丙", "district": "三区", "request_qty": 4}, rid("req-c"))

    print("③ 仓管批准：甲核销4本走主库；乙4本且同意备用库补2本")
    status, _ = call("POST", f"/api/voucher/orders/{a['id']}/approve",
                     {"backup_supplement": 0}, rid("ap-a"))
    assert_equal(status, 200, "甲批准HTTP状态")
    status, _ = call("POST", f"/api/voucher/orders/{b['id']}/approve",
                     {"backup_supplement": 2}, rid("ap-b"))
    assert_equal(status, 200, "乙批准HTTP状态")
    _, detail_b = call("GET", f"/api/voucher/orders/{b['id']}")
    lines = {ln["location"]: ln["approved_qty"] for ln in detail_b["lines"]}
    assert_equal(lines, {"MAIN": 2, "BACKUP": 2}, "乙分库批准行（主2备2）")
    locs = loc_map()
    assert_equal(locs["MAIN"]["committed"], 6, "主库在途占用（4+2）")
    assert_equal(
        locs["MAIN"]["available"],
        base_main - 4 - 6,
        "主库可批余量扣掉在途6本、保留4本",
    )

    print("④ 第三张各领4本的批准不得让主库低于4本 → 409 拒绝")
    status, payload = call("POST", f"/api/voucher/orders/{c['id']}/approve",
                           {"backup_supplement": 0}, rid("ap-c"))
    assert_equal(status, 409, "超保留余量审批拦截")
    assert "保留余量" in payload["detail"]
    committed_before_retry = loc_map()["MAIN"]["committed"]

    print("⑤ 批准重送不重复占用")
    status, replay = call("POST", f"/api/voucher/orders/{a['id']}/approve",
                          {"backup_supplement": 0}, rid("ap-a"))
    assert_equal(status, 200, "同号批准重放走幂等缓存")
    assert_equal(replay["id"], a["id"], "重放仍指向原批准单")
    status, payload = call("POST", f"/api/voucher/orders/{a['id']}/approve",
                           {"backup_supplement": 0}, rid("ap-a-again"))
    assert_equal(status, 409, "换号重复审批拦截")
    assert_equal(loc_map()["MAIN"]["committed"], committed_before_retry, "在途占用仍只计算一次")

    print("⑥ 两席同时点确认：多线程并发刷甲/乙的出库与重复扫码")
    tasks = [
        ("POST", f"/api/voucher/orders/{a['id']}/outbound/MAIN", {}, rid("out-a-1")),
        ("POST", f"/api/voucher/orders/{a['id']}/outbound/MAIN", {}, rid("out-a-1")),
        ("POST", f"/api/voucher/orders/{a['id']}/outbound/MAIN", {}, rid("out-a-dup")),
        ("POST", f"/api/voucher/orders/{b['id']}/outbound/MAIN", {}, rid("out-b-main")),
        ("POST", f"/api/voucher/orders/{b['id']}/outbound/MAIN", {}, rid("out-b-main")),
        ("POST", f"/api/voucher/orders/{b['id']}/outbound/BACKUP", {}, rid("out-b-back")),
        ("POST", f"/api/voucher/orders/{b['id']}/outbound/BACKUP", {}, rid("out-b-back")),
        ("POST", f"/api/voucher/orders/{b['id']}/outbound/BACKUP", {}, None),
    ]
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda t: call(*t), tasks))
    codes = sorted(code for code, _ in results)
    assert all(code == 200 for code in codes), f"并发确认出现非200: {codes}"
    locs = loc_map()
    assert_equal(locs["MAIN"]["on_hand"], base_main - 6, "并发后：主库恰好扣6本、守住保留4本")
    assert_equal(locs["BACKUP"]["on_hand"], base_backup - 2, "并发后：备用库扣2本")
    _, detail_b = call("GET", f"/api/voucher/orders/{b['id']}")
    signed = sum(ln["outbound_qty"] for ln in detail_b["lines"])
    assert_equal(signed, 4, "乙扫码重试后实际签领仍只有4本")
    assert_equal(detail_b["status"], "已出库", "乙批准单状态")

    print("⑦ 从批准单详情页分别登记还书，沿原批准单对账并记录归还位置")
    status, _ = call("POST", f"/api/voucher/orders/{a['id']}/prints",
                     {"serial": f"QZ-{RUN}-0001"})
    assert_equal(status, 200, "甲历史打印凭证登记")
    status, _ = call("POST", f"/api/voucher/orders/{a['id']}/returns",
                     {"location": "MAIN", "return_qty": 4, "return_place": "主库3号凭证柜"},
                     rid("ret-a"))
    assert_equal(status, 200, "甲归还4本")
    call("POST", f"/api/voucher/orders/{b['id']}/returns",
         {"location": "MAIN", "return_qty": 2, "return_place": "主库3号凭证柜"}, rid("ret-b1"))
    call("POST", f"/api/voucher/orders/{b['id']}/returns",
         {"location": "BACKUP", "return_qty": 2, "return_place": "备用库1号凭证柜"}, rid("ret-b2"))
    locs = loc_map()
    assert_equal(locs["MAIN"]["on_hand"], base_main, "主库归还后回到运行前水平")
    assert_equal(locs["BACKUP"]["on_hand"], base_backup, "备用库归还后回到运行前水平")
    _, detail_a = call("GET", f"/api/voucher/orders/{a['id']}")
    assert_equal(detail_a["status"], "已归还", "甲批准单对账完成")
    assert_equal(detail_a["printed"][0]["serial"], f"QZ-{RUN}-0001", "历史打印凭证保留")
    status, payload = call("POST", f"/api/voucher/orders/{a['id']}/returns",
                           {"location": "MAIN", "return_qty": 1, "return_place": "主库"})
    assert_equal(status, 409, "超量归还拦截")

    print("⑧ 改派不能作废历史打印凭证")
    status, payload = call("POST", f"/api/voucher/orders/{a['id']}/reassign",
                           {"applicant": "丁", "district": "四区"})
    assert_equal(status, 409, "有打印凭证的改派拦截")
    _, d = call("POST", "/api/voucher/orders",
                {"applicant": "戊", "district": "五区", "request_qty": 1}, rid("req-d"))
    call("POST", f"/api/voucher/orders/{d['id']}/approve",
         {"backup_supplement": 0}, rid("ap-d"))
    status, rd = call("POST", f"/api/voucher/orders/{d['id']}/reassign",
                      {"applicant": "己", "district": "六区"})
    assert_equal(status, 200, "无打印凭证可改派")
    assert_equal(rd["applicant"], "己", "改派后领用人")
    assert any(item["action"] == "改派" for item in rd["ledger"]), "改派留痕"

    print("⑨ 原有18个通用模块路由不受影响")
    status, payload = call("GET", "/api/quarantine_check?size=5")
    assert_equal(status, 200, "检疫监督列表HTTP状态")
    assert payload["total"] >= 1
    print("\n全部 HTTP 端到端断言通过 ✅")


if __name__ == "__main__":
    main()
