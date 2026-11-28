"""本地登记处：保存工作室、报名方、销售方交换来的合成资料。

登记处只负责存查和按授权来源写入，不做观看判定；判定在 ``album.policy``。
"""
from __future__ import annotations

from typing import Iterable, Optional

from .model import (
    Account,
    Asset,
    Attestation,
    CacheEventRecord,
    Claim,
    Clock,
    Consent,
    IncomingChange,
    Order,
    Person,
)


class Registry:
    def __init__(self, clock: Optional[Clock] = None):
        self.clock = clock or Clock()
        self.people: dict[str, Person] = {}
        self.accounts: dict[str, Account] = {}
        self.attestations: dict[str, Attestation] = {}
        self.claims: dict[str, Claim] = {}
        self.consents: dict[str, Consent] = {}
        self.orders: dict[str, Order] = {}
        self.assets: dict[str, Asset] = {}
        self.group_trips: dict[str, str] = {}
        self.changes: list[IncomingChange] = []
        self.cache_events: list[CacheEventRecord] = []

    # ---- 基础存查 -----------------------------------------------------

    def add_person(self, person: Person) -> None:
        self.people[person.id] = person

    def add_account(self, account: Account) -> None:
        self.accounts[account.id] = account

    def add_attestation(self, attestation: Attestation) -> None:
        self.attestations[attestation.id] = attestation

    def add_claim(self, claim: Claim) -> None:
        self.claims[claim.id] = claim

    def add_consent(self, consent: Consent) -> None:
        self.consents[consent.id] = consent

    def add_order(self, order: Order) -> None:
        self.orders[order.id] = order

    def register_asset(self, asset: Asset) -> None:
        """工作室补登素材。"""
        self.assets[asset.id] = asset
        self.group_trips.setdefault(asset.group, asset.trip)

    def record_change(self, change: IncomingChange) -> None:
        self.changes.append(change)

    def record_cache_event(self, event: CacheEventRecord) -> None:
        self.cache_events.append(event)

    def asset(self, asset_id: str) -> Asset:
        if asset_id not in self.assets:
            raise KeyError(f"未知图像版本: {asset_id}")
        return self.assets[asset_id]

    def account(self, account_id: str) -> Account:
        if account_id not in self.accounts:
            raise KeyError(f"未知账户: {account_id}")
        return self.accounts[account_id]

    def trip_of_group(self, group: str) -> Optional[str]:
        return self.group_trips.get(group)

    # ---- 关系与资格查询 -----------------------------------------------

    def active_attestations(self, account_id: str, depicted: str, trip: str):
        return [
            item
            for item in self.attestations.values()
            if item.account == account_id
            and item.depicted == depicted
            and item.trip == trip
        ]

    def active_claims(self, account_id: str, depicted: str, trip: str) -> list[Claim]:
        return [
            item
            for item in self.claims.values()
            if item.account == account_id
            and item.depicted == depicted
            and item.trip == trip
            and item.active
        ]

    def claims_for_depicted(self, depicted: str, trip: str) -> list[Claim]:
        return [
            item
            for item in self.claims.values()
            if item.depicted == depicted and item.trip == trip
        ]

    def active_consents(self, depicted: str, viewer: str, group: str) -> list[Consent]:
        return [
            item
            for item in self.consents.values()
            if item.depicted == depicted
            and item.viewer == viewer
            and item.group == group
            and item.active
        ]

    def assets_of_group(self, group: str) -> list[Asset]:
        return [item for item in self.assets.values() if item.group == group]

    # ---- 工作室补正入镜关系 -------------------------------------------

    def correct_roster(
        self,
        asset_id: str,
        resolved: Iterable[str],
        unresolved: Iterable[str] = (),
    ) -> Asset:
        """用工作室补正后的入镜清单覆盖该版本，旧判断保留在 roster_history。"""
        asset = self.asset(asset_id)
        snapshot = {
            "roster_version": asset.roster_version,
            "visible": list(asset.visible),
            "unresolved": list(asset.unresolved),
            "at": self.clock.now,
        }
        updated = Asset(
            id=asset.id,
            group=asset.group,
            trip=asset.trip,
            revision=asset.revision,
            quality=asset.quality,
            visible=tuple(resolved),
            unresolved=tuple(unresolved),
            file_digest=asset.file_digest,
            file_path=asset.file_path,
            roster_version=asset.roster_version + 1,
            roster_history=asset.roster_history + (snapshot,),
            withdrawn=asset.withdrawn,
        )
        self.assets[asset_id] = updated
        return updated

    def withdraw_asset(self, asset_id: str, reason: str = "") -> Asset:
        asset = self.asset(asset_id)
        updated = Asset(**{**asset.__dict__, "withdrawn": True})
        self.assets[asset_id] = updated
        return updated
