"""端到端演练：团体研学相册的三权分立阅片流程。

运行：python3 demo.py
全程只用合成编号和色块，不接真实图像或人脸数据。
"""
from __future__ import annotations

import json
from pathlib import Path

from album.errors import VerificationError
from album.model import Asset
from album.seed import (
    TRIP_ID,
    build_registry,
    load_cache_event_records,
    load_change_records,
)
from album.service import AlbumService

OUT_DIR = Path(__file__).resolve().parent / "local_data" / "deliveries"


def hr(title: str) -> None:
    print(f"\n{'=' * 72}\n{title}\n{'=' * 72}")


def show_decision(label: str, decision) -> None:
    if decision.allowed:
        print(f"[允许] {label} -> {decision.asset_id}（依据 {decision.basis_hash()[:10]}…）")
    else:
        print(f"[拒绝] {label} -> {decision.asset_id}")
        print(f"       对外状态：{decision.public_message}")
        print(f"       主管缺项：{list(decision.denied_reasons)}")


def main() -> None:
    service = AlbumService(build_registry())
    service.cache.register_endpoint("cache-north", "北端缓存")
    service.cache.register_endpoint("cache-south", "南端缓存")

    # 缓存端自带的历史访问记录先接入（published/fetched）。
    for record in load_cache_event_records():
        service.cache.replay_event(record)

    hr("1. 订购资格 ≠ 阅片资格：付款人 A-3 能查账务，看不了图")
    billing = service.orders.billing("A-3")
    print("账务订单：", [(item.id, item.albums) for item in billing])
    show_decision("A-3 直接请求 IMG-B", service.evaluate("A-3", "IMG-B", "masked"))
    try:
        service.registration.request_claim(
            "C-X", "A-3", "pupil-1", TRIP_ID, order_id="ORD-9"
        )
    except VerificationError as exc:
        print(f"[拦截] 凭订单号认领别家孩子：{exc}")
    try:
        service.registration.request_claim(
            "C-X", "A-1", "pupil-2", TRIP_ID, adjacent_subjects=("pupil-2",)
        )
    except VerificationError as exc:
        print(f"[拦截] 凭照片相邻位置认领：{exc}")

    hr("2. 报名方核实关系后，家长以本人身份认领")
    claim = service.registration.request_claim("C-5", "A-5", "pupil-1", TRIP_ID)
    print(f"[认领] {claim.id} 账户 A-5 对 pupil-1 的行程阅片资格（存证 {claim.attestation}）")
    # 第二位监护人缺第三方同意，合影暂不可看。
    show_decision("A-5 请求遮挡合影 IMG-B", service.evaluate("A-5", "IMG-B", "masked"))
    service.consents.grant(
        "OK-5", "pupil-2", "A-5", "family-frame", "masked", granted_by="A-2"
    )
    print("[同意] OK-5：允许 A-5 看 family-frame，最高清晰度 masked")
    show_decision("补同意后 A-5 请求 IMG-B", service.evaluate("A-5", "IMG-B", "masked"))

    hr("3. 学员按既定登记规则办理本人阅片")
    self_claim = service.registration.request_claim("C-6", "A-6", "pupil-3", TRIP_ID)
    print(f"[本人阅片] {self_claim.id} 学员 A-6 自服务认领成功")

    hr("4. 逐版本判定：遮挡可看 ≠ 高清可看；两版都满足时可选择")
    show_decision("A-2 请求遮挡版 IMG-B", service.evaluate("A-2", "IMG-B", "masked"))
    show_decision("A-2 请求高清版 IMG-A", service.evaluate("A-2", "IMG-A", "full"))
    choice = service.choose_version("A-1", "family-frame", "full")
    print("A-1 的高清可选版本：", [item.asset_id for item in choice.allowed])

    hr("5. 实际打开获准版本：合成图块 + 入镜标签落到本地")
    token = service.publish("A-2", "IMG-B", "masked", "cache-south")
    delivery = service.deliver(token.token, OUT_DIR)
    print(f"图块：{delivery.image_path}")
    print(f"标签：{delivery.label_path}")
    print(delivery.label_path.read_text(encoding="utf-8"))

    hr("6. 工作室补正 IMG-A 入镜关系（visitor-unresolved 尚未核清）")
    correction = next(
        item for item in load_change_records() if item.action == "correct_roster"
    )
    service.correct_roster(correction)
    asset_a = service.registry.asset("IMG-A")
    print("补正后 visible：", asset_a.visible, " unresolved：", asset_a.unresolved)
    show_decision("A-1 再开高清 IMG-A", service.evaluate("A-1", "IMG-A", "full"))
    show_decision("同组遮挡 IMG-B 不受影响", service.evaluate("A-1", "IMG-B", "masked"))
    show_decision("单人 IMG-C 不受影响", service.evaluate("A-1", "IMG-C", "full"))
    # 历史凭据重判：补正前发布的 IMG-A 凭据打不开了。
    old_token = service.publish("A-1", "IMG-C", "full", "cache-north")
    print(f"[凭据] {old_token.token} 发布时绑定依据 {old_token.basis_hash[:10]}…")

    hr("7. 报名方停止 A-2 的代办权（不影响 A-1）")
    stop_change = next(item for item in load_change_records() if item.action == "stop")
    service.stop_claim_by_change(stop_change)
    show_decision("A-2 停止后请求 IMG-B", service.evaluate("A-2", "IMG-B", "masked"))
    show_decision("A-1 仍可请求 IMG-B", service.evaluate("A-1", "IMG-B", "masked"))
    print("未落实停止交付：",
          json.dumps(service.reports.unfulfilled_stops(as_account="A-4"),
                     ensure_ascii=False))
    service.cache.acknowledge_stop("cache-south", "IMG-B", "A-2")
    service.cache.acknowledge_stop("cache-north", "IMG-B", "A-2")
    print("两端均确认后未落实项：",
          service.reports.unfulfilled_stops(as_account="A-4"))

    hr("8. 主管核查：缺同意矩阵、入镜履历、历史观看者隔离")
    unresolved = service.reports.unresolved_versions(as_account="A-4")
    print("仍缺核清的版本：", [(row["asset"], row["unresolved"]) for row in unresolved])
    history_staff = service.reports.access_history(as_account="A-4")
    print("主管可见历史事件：", [event.id for event in history_staff])
    history_late = service.reports.access_history(as_account="A-7")
    print("后加入相册的成年人 A-7 可见历史：", history_late)

    hr("9. 主管补登一组新裁剪（含 pupil-3），学员本人可看")
    service.registry.register_asset(
        Asset(
            id="IMG-E", group="single-frame", trip=TRIP_ID, revision=1,
            quality="full", visible=("pupil-3",), unresolved=(),
            file_digest="ab" * 32, file_path="",
        )
    )
    show_decision("A-6 请求本人成片 IMG-E", service.evaluate("A-6", "IMG-E", "full"))
    pupil_token = service.publish("A-6", "IMG-E", "full", "cache-north")
    pupil_delivery = service.deliver(pupil_token.token, OUT_DIR)
    print(f"学员图块：{pupil_delivery.image_path}")

    hr("10. 家长再次办理本人/代办阅片（幂等）")
    again = service.registration.request_claim("C-5", "A-5", "pupil-1", TRIP_ID)
    print(f"重复认领返回同一条资格：{again.id}（status={again.status}）")

    print("\n演练完成。交付目录：", OUT_DIR)


if __name__ == "__main__":
    main()
