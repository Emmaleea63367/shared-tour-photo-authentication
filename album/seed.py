"""把 materials/ 下的合成交换资料装入本地登记处。

交换资料是外部各业务方报入的快照；本模块只做映射，不执行任何授权判定。
另补入少量演练实体（第二位监护人、符合本人阅片规则的学员）以覆盖完整流程。
"""
from __future__ import annotations

import json
from pathlib import Path

from .model import Account, Asset, Claim, Consent, Person
from .registry import Registry

MATERIALS_DIR = Path(__file__).resolve().parents[1] / "materials"
IMAGES_DIR = Path(__file__).resolve().parents[1] / "images"
TRIP_ID = "trip-3"


def _load(name: str):
    return json.loads((MATERIALS_DIR / f"{name}.json").read_text(encoding="utf-8"))


def build_registry(clock=None) -> Registry:
    registry = Registry(clock=clock)

    # ---- 入镜对象 -----------------------------------------------------
    registry.add_person(Person(id="pupil-1", kind="pupil", display_name="学员一"))
    registry.add_person(Person(id="pupil-2", kind="pupil", display_name="学员二"))
    registry.add_person(
        Person(id="pupil-3", kind="pupil", display_name="学员三",
               age=17, self_service=True)
    )
    registry.add_person(Person(id="other-guest", kind="guest", display_name="随行宾客"))
    registry.add_person(
        Person(id="visitor-unresolved", kind="guest", resolved=False,
               display_name="未核清访客")
    )

    # ---- 账户：交换资料中的四个 + 演练补充账户 --------------------------
    for row in _load("accounts"):
        registry.add_account(
            Account(id=row["id"], kind=row["kind"],
                    subject=row["subject"], source=row["source"])
        )
    registry.add_account(Account("A-5", "guardian", "g12", "school"))
    registry.add_account(Account("A-6", "pupil", "pupil-3", "school"))
    registry.add_account(Account("A-7", "guardian", "g19", "school"))  # 后加入相册的成年人

    # ---- 报名方关系存证 -----------------------------------------------
    from .model import Attestation

    for attestation in (
        Attestation("AT-1", "A-1", "pupil-1", TRIP_ID, "guardian", "school", 10),
        Attestation("AT-2", "A-2", "pupil-2", TRIP_ID, "guardian", "school", 11),
        Attestation("AT-5", "A-5", "pupil-1", TRIP_ID, "guardian", "school", 12),
        Attestation("AT-6", "A-6", "pupil-3", TRIP_ID, "self", "school", 13),
        Attestation("AT-7", "A-7", "pupil-2", TRIP_ID, "guardian", "school", 14),
    ):
        registry.add_attestation(attestation)

    # ---- 已核清的认领 -------------------------------------------------
    for row in _load("claims"):
        registry.add_claim(
            Claim(
                id=row["id"],
                account=row["account"],
                depicted=row["depicted"],
                trip=row["trip"],
                status=row["status"],
                attestation=f"AT-{row['id'].split('-')[1]}",
                created_at=20,
            )
        )

    # ---- 正式阅览同意 -------------------------------------------------
    for row in _load("consents"):
        registry.add_consent(
            Consent(
                id=row["id"],
                depicted=row["depicted"],
                viewer=row["viewer"],
                group=row["group"],
                maximum_quality=row["maximum_quality"],
                status=row["status"],
                granted_by="external-registration",
                granted_at=30,
            )
        )

    # ---- 图像版本 -----------------------------------------------------
    for row in _load("assets"):
        registry.register_asset(
            Asset(
                id=row["id"],
                group=row["group"],
                trip=TRIP_ID,
                revision=row["revision"],
                quality=row["quality"],
                visible=tuple(row["visible"]),
                unresolved=(),
                file_digest=row["file_digest"],
                file_path=str(IMAGES_DIR / f"{row['id']}.png"),
            )
        )

    # ---- 订单：付款人替全组下单 ----------------------------------------
    from .model import Order

    registry.add_order(
        Order(id="ORD-9", trip=TRIP_ID, group="family-frame",
              payer="A-3", albums=6, at=40)
    )
    return registry


def load_changes():
    return _load("changes")


def load_change_records():
    """把交换资料中的变更字典转成领域对象。"""
    from .model import IncomingChange

    return [IncomingChange(**row) for row in _load("changes")]


def load_cache_events():
    return _load("cache_events")


def load_cache_event_records():
    from .model import CacheEventRecord

    return [CacheEventRecord(**row) for row in _load("cache_events")]
