"""阅片台门面：编排订购、核实、同意、策略、缓存和主管视图。"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .cache import CacheService, ViewingCredential
from .consent import ConsentService
from .errors import AlbumError, AuthError
from .model import DENIAL_ASSET_WITHDRAWN, IncomingChange
from .policy import PolicyEngine, VersionChoice
from .registration import RegistrationService
from .registry import Registry
from .reports import SupervisorReport
from .orders import OrderService
from .tiles import deliver_tile


@dataclass
class Delivery:
    """一次实际交付：图块路径、标签侧车路径和所用凭据。"""

    token: ViewingCredential
    image_path: Path
    label_path: Path


class AlbumService:
    def __init__(self, registry: Registry):
        self.registry = registry
        self.registration = RegistrationService(registry)
        self.consents = ConsentService(registry)
        self.orders = OrderService(registry)
        self.policy = PolicyEngine(registry)
        self.cache = CacheService(registry)
        self.reports = SupervisorReport(self)

    # ---- 观看判定与选版 -----------------------------------------------

    def evaluate(self, viewer: str, asset_id: str, requested_quality: str):
        return self.policy.evaluate(viewer, asset_id, requested_quality)

    def choose_version(self, viewer: str, group: str, requested_quality: str) -> VersionChoice:
        return self.policy.choose_version(viewer, group, requested_quality)

    def publish(self, viewer: str, asset_id: str, requested_quality: str,
                endpoint_id: str) -> ViewingCredential:
        decision = self.evaluate(viewer, asset_id, requested_quality)
        return self.cache.publish(decision, endpoint_id)

    def open(self, token_id: str) -> tuple[ViewingCredential, object]:
        return self.cache.open(token_id, self.policy)

    def deliver(self, token_id: str, output_dir: Path) -> Delivery:
        """打开凭据并把合成图块与标签落到本地。"""
        token, decision = self.open(token_id)
        asset = self.registry.asset(token.asset_id)
        image_path, label_path = deliver_tile(
            Path(output_dir), asset, decision
        )
        return Delivery(token=token, image_path=image_path, label_path=label_path)

    # ---- 停止交付编排 -------------------------------------------------

    def _sweep_asset(self, asset_id: str, reason: str) -> None:
        """某版本判定基础变化后，对所有当前观看者重新判定并停止失效交付。"""
        asset = self.registry.asset(asset_id)
        viewers = {token.viewer for token in self.cache.credentials.values()
                   if token.asset_id == asset_id}
        for viewer in viewers:
            decision = self.evaluate(viewer, asset_id, asset.quality)
            if not decision.allowed:
                self.cache.stop_delivery(
                    asset_id, viewer, reason, undelivered_only=True
                )

    def correct_roster(self, change: IncomingChange) -> object:
        """工作室补正某版本入镜关系；旧缓存凭据不得沿用被否定的判断。"""
        if change.authority != "studio":
            raise AuthError("入镜关系补正只能由工作室报入")
        resolved = [item for item in change.detail if not _is_unresolved(self.registry, item)]
        unresolved = [item for item in change.detail if _is_unresolved(self.registry, item)]
        asset = self.registry.correct_roster(change.target, resolved, unresolved)
        self.registry.record_change(change)
        self._sweep_asset(asset.id, f"roster_correction:{change.id}")
        return asset

    def stop_claim_by_change(self, change: IncomingChange) -> object:
        """报名方停止某位监护人的代办权（多位监护人互不影响）。"""
        if change.authority != "school":
            raise AuthError("代办停止只能由报名方报入")
        claim = self.registration.stop_claim(change.target, as_authority="school")
        self.registry.record_change(change)
        # 该观看者在行程内所有版本都要重判；不合法的版本立即停止交付。
        for asset in self.registry.assets.values():
            if asset.trip == claim.trip:
                self._sweep_asset(asset.id, f"claim_stopped:{change.id}")
        return claim

    def apply_change(self, change: IncomingChange) -> str:
        if change.action == "correct_roster":
            self.correct_roster(change)
        elif change.action == "stop":
            self.stop_claim_by_change(change)
        else:
            raise AlbumError(f"未知变更动作: {change.action}")
        return change.action

    def revoke_consent(self, consent_id: str, *, as_account: str) -> object:
        revoked = self.consents.revoke(consent_id, as_account=as_account)
        # 同意撤销后，所有相关版本的缓存凭据按新判断停止。
        for asset in self.registry.assets.values():
            if asset.group == revoked.group:
                self._sweep_asset(asset.id, f"consent_revoked:{consent_id}")
        return revoked

    def withdraw_asset(self, asset_id: str, *, as_account: str) -> object:
        account = self.registry.account(as_account)
        if account.kind != "staff":
            raise AuthError("只有摄影主管可以下架版本")
        asset = self.registry.withdraw_asset(asset_id, "withdrawn")
        self._sweep_asset(asset_id, DENIAL_ASSET_WITHDRAWN)
        return asset


def _is_unresolved(registry: Registry, subject_id: str) -> bool:
    person = registry.people.get(subject_id)
    return person is not None and not person.resolved
