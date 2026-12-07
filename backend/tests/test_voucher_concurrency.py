"""高并发压力验证：多席同时点击出库确认 / 扫码重试，主库绝不跌破保留余量。

每次运行使用独立幂等键命名空间，可在同一数据库上连续执行。
"""
from __future__ import annotations

import json
import sys
import uuid
from concurrent.futures import ThreadPoolExecutor
from urllib import request as urlrequest
from urllib.error import HTTPError

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8013"
RUN = uuid.uuid4().hex[:8]


def rid(name: str) -> str:
    return f"stress-{RUN}-{name}"


def call(method, path, body=None, request_id=None):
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


def get_locs():
    _, payload = call("GET", "/api/voucher/locations")
    return {x["code"]: x for x in payload["locations"]}


def main():
    initial = get_locs()
    main0 = initial["MAIN"]
    # 业务断言基于干净初始台账：主/备各 10 本、保留 4 本、无在途占用。
    if main0["on_hand"] != 10 or initial["BACKUP"]["on_hand"] != 10 \
            or main0["committed"] or initial["BACKUP"]["committed"]:
        raise AssertionError(
            "测试需要专用干净库启动服务，例如："
            "WORKBENCH_DB=/tmp/voucher.sqlite3 uvicorn --app-dir backend app.main:app"
        )
    # 主库可批容量 = 在库 - 保留 - 在途；5 张各 4 本的单只有容量/4 张能批，其余必须 409。
    capacity = max(main0["available"], 0)
    expect_approved = capacity // 4
    order_ids = []
    for i in range(5):
        _, order = call("POST", "/api/voucher/orders",
                        {"applicant": f"经办{i}", "district": f"区{i}", "request_qty": 4},
                        rid(f"create-{i}"))
        order_ids.append(order["id"])
    approve_results = [
        call("POST", f"/api/voucher/orders/{oid}/approve",
             {"backup_supplement": 0}, rid(f"approve-{oid}"))
        for oid in order_ids
    ]
    approved = [code for code, _ in approve_results if code == 200]
    rejected = [code for code, _ in approve_results if code == 409]
    assert len(approved) == expect_approved and len(rejected) == 5 - expect_approved, \
        approve_results
    print(f"✓ 5 张各 4 本的主库批准：{len(approved)} 张通过、{len(rejected)} 张 409"
          f"（可批容量 {capacity} 本，保留 {main0['reserve_qty']} 本不可击穿）")

    # 对第一张获批的单子用 30 个线程同时点「确认出库」，一半同幂等键、一半裸请求。
    oid = next(oid for oid, (code, _) in zip(order_ids, approve_results) if code == 200)
    tasks = []
    for _ in range(15):
        tasks.append(("POST", f"/api/voucher/orders/{oid}/outbound/MAIN", {}, rid("out-key")))
    for _ in range(15):
        tasks.append(("POST", f"/api/voucher/orders/{oid}/outbound/MAIN", {}, None))
    with ThreadPoolExecutor(max_workers=30) as pool:
        results = list(pool.map(lambda t: call(*t), tasks))
    assert all(code == 200 for code, _ in results), [c for c, _ in results]
    main_after = get_locs()["MAIN"]
    assert main_after["on_hand"] == main0["on_hand"] - 4, (main0, main_after)
    _, detail = call("GET", f"/api/voucher/orders/{oid}")
    assert detail["lines"][0]["outbound_qty"] == 4
    assert detail["status"] == "已出库"
    print(f"✓ 30 并发出库确认（15 同号 + 15 裸请求）：主库只扣 4 本，"
          f"在库 {main_after['on_hand']} 本（≥ 保留 {main_after['reserve_qty']} 本）")

    # 跨单并发：新单按主库实时余量分配，其余走备用库，与上一张单的归还同时发生。
    locs = get_locs()
    main_take = min(2, max(locs["MAIN"]["available"], 0))
    backup_take = 4 - main_take
    assert locs["BACKUP"]["available"] >= backup_take, locs
    _, second = call("POST", "/api/voucher/orders",
                     {"applicant": "乙", "district": "二区", "request_qty": 4}, rid("second"))
    ap_code, _ = call("POST", f"/api/voucher/orders/{second['id']}/approve",
                      {"backup_supplement": backup_take}, rid("second-ap"))
    assert ap_code == 200, "按实时余量分配的批准必须成功"
    mixed = [
        ("POST", f"/api/voucher/orders/{oid}/returns",
         {"location": "MAIN", "return_qty": 4, "return_place": "主库3号柜"}, rid("return")),
        ("POST", f"/api/voucher/orders/{oid}/returns",
         {"location": "MAIN", "return_qty": 4, "return_place": "主库3号柜"}, rid("return")),
    ]
    if main_take:
        mixed += [
            ("POST", f"/api/voucher/orders/{second['id']}/outbound/MAIN", {}, rid("second-main")),
            ("POST", f"/api/voucher/orders/{second['id']}/outbound/MAIN", {}, rid("second-main")),
        ]
    if backup_take:
        mixed.append(
            ("POST", f"/api/voucher/orders/{second['id']}/outbound/BACKUP", {},
             rid("second-back")),
        )
    with ThreadPoolExecutor(max_workers=5) as pool:
        mixed_results = list(pool.map(lambda t: call(*t), mixed))
    assert all(code == 200 for code, _ in mixed_results), mixed_results
    final = get_locs()
    expect_main = main_after["on_hand"] - main_take + 4
    expect_backup = locs["BACKUP"]["on_hand"] - backup_take
    assert final["MAIN"]["on_hand"] == expect_main, final
    assert final["BACKUP"]["on_hand"] == expect_backup, final
    assert final["MAIN"]["on_hand"] >= final["MAIN"]["reserve_qty"]
    print(f"✓ 出库与归还并发互不串账（主{main_take}/备{backup_take}）："
          f"主库 {final['MAIN']['on_hand']}、备用库 {final['BACKUP']['on_hand']}")
    print("\n并发压力断言全部通过 ✅")


if __name__ == "__main__":
    main()
