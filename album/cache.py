"""缓存端：本地观看凭据、停止交付与访问记录。

缓存端保存的是带判定依据的观看凭据，而不是永久通行证：

* 发布（published）时按当时策略签发凭据，记录依据哈希和入镜清单版本；
* 每次打开（fetched）都回到登记处按*当前*登记重判，工作室补正入镜关系后，
  旧凭据沿用不了被否定的旧判断，会被当场撤销；
* 失去观看权的版本，已投到端上但尚未领取的链接要停止交付，已停止的指令按端追踪；
* 确曾发生的观看历史完整保留给摄影主管核查，但不向后来才加入相册的成年人展示。
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .errors import AuthError
from .model import CacheEventRecord, Decision
from .registry import Registry


@dataclass
class CacheEndpoint:
    id: str
    name: str
    # 已下发、尚未确认完成停止的指令（按 asset+viewer）。
    pending_stops: dict[tuple[str, str], int] = field(default_factory=dict)


@dataclass
class ViewingCredential:
    token: str
    asset_id: str
    viewer: str
    endpoint_id: str
    requested_quality: str
    issued_at: int
    basis_hash: str
    roster_version: int
    active: bool = True
    revoked_reason: str = ""


class CacheService:
    def __init__(self, registry: Registry):
        self.registry = registry
        self.endpoints: dict[str, CacheEndpoint] = {}
        self.credentials: dict[str, ViewingCredential] = {}
        self._seq = 0

    def register_endpoint(self, endpoint_id: str, name: str = "") -> CacheEndpoint:
        endpoint = CacheEndpoint(endpoint_id, name or endpoint_id)
        self.endpoints[endpoint_id] = endpoint
        return endpoint

    def _log(self, event_id: str, asset: str, viewer: str, event: str,
             endpoint: str, reason: str = "") -> CacheEventRecord:
        record = CacheEventRecord(
            id=event_id,
            asset=asset,
            viewer=viewer,
            at=self.registry.clock.now,
            event=event,
            endpoint=endpoint,
            reason=reason,
        )
        self.registry.record_cache_event(record)
        return record

    def _next_id(self, prefix: str) -> str:
        self._seq += 1
        return f"{prefix}-{self._seq}"

    # ---- 发布与打开 ---------------------------------------------------

    def publish(self, decision: Decision, endpoint_id: str) -> ViewingCredential:
        """依据一次允许判定向缓存端发布观看链接。"""
        if not decision.allowed:
            raise AuthError("判定未通过，不能发布观看凭据")
        if endpoint_id not in self.endpoints:
            raise KeyError(f"未知缓存端: {endpoint_id}")
        asset = self.registry.asset(decision.asset_id)
        token = ViewingCredential(
            token=self._next_id("TOK"),
            asset_id=asset.id,
            viewer=decision.viewer,
            endpoint_id=endpoint_id,
            requested_quality=decision.requested_quality,
            issued_at=self.registry.clock.now,
            basis_hash=decision.basis_hash(),
            roster_version=asset.roster_version,
        )
        self.credentials[token.token] = token
        self._log(self._next_id("EV"), asset.id, decision.viewer,
                  "published", endpoint_id)
        return token

    def open(self, token_id: str, policy) -> tuple[ViewingCredential, Decision]:
        """打开已发布的版本：强制按当前登记重新判定。"""
        token = self.credentials.get(token_id)
        if token is None:
            raise KeyError(token_id)
        if not token.active:
            raise AuthError("该观看凭据已撤销，不能打开")
        decision = policy.evaluate(
            token.viewer, token.asset_id, token.requested_quality
        )
        if not decision.allowed:
            # 入镜补正、同意撤销或认领停止导致旧判断失效：立即撤销凭据。
            token.active = False
            token.revoked_reason = ";".join(decision.denied_reasons)
            self._log(self._next_id("EV"), token.asset_id, token.viewer,
                      "revoked", token.endpoint_id, token.revoked_reason)
            raise AuthError(decision.public_message)
        asset = self.registry.asset(token.asset_id)
        token.roster_version = asset.roster_version
        token.basis_hash = decision.basis_hash()
        self._log(self._next_id("EV"), token.asset_id, token.viewer,
                  "fetched", token.endpoint_id)
        return token, decision

    # ---- 停止交付 -----------------------------------------------------

    def stop_delivery(self, asset_id: str, viewer: str, reason: str,
                      *, undelivered_only: bool = False) -> list[str]:
        """对某观看者失去观看权的版本，通知所有持有端停止交付。

        undelivered_only=True 时只吊销“已发布但从未打开”的凭据；已经打开过的
        凭据保持可重判状态，下次 open 时按当前登记撤销，从而保留旧判断被否定
        的完整痕迹。无论哪条路径，端上的停止指令都会立即下发。
        """
        affected: list[str] = []
        for endpoint in self.endpoints.values():
            endpoint.pending_stops[(asset_id, viewer)] = self.registry.clock.now
            affected.append(endpoint.id)
        delivered = {
            (event.asset, event.viewer)
            for event in self.registry.cache_events
            if event.event == "fetched"
        }
        for token in self.credentials.values():
            if (
                token.asset_id == asset_id
                and token.viewer == viewer
                and token.active
                and (not undelivered_only
                     or (token.asset_id, token.viewer) not in delivered)
            ):
                token.active = False
                token.revoked_reason = reason
        self._log(self._next_id("EV"), asset_id, viewer, "stopped",
                  ",".join(affected), reason)
        return affected

    def acknowledge_stop(self, endpoint_id: str, asset_id: str, viewer: str) -> None:
        """缓存端确认停止指令已落实（端上未领取链接已撤回）。"""
        endpoint = self.endpoints[endpoint_id]
        endpoint.pending_stops.pop((asset_id, viewer), None)
        self._log(self._next_id("EV"), asset_id, viewer, "stop-acknowledged",
                  endpoint_id)

    def unfulfilled_stops(self) -> list[dict]:
        """主管视图：还有哪些端没落实停止交付。"""
        return [
            {
                "endpoint": endpoint.id,
                "asset": asset_id,
                "viewer": viewer,
                "since": since,
            }
            for endpoint in self.endpoints.values()
            for (asset_id, viewer), since in endpoint.pending_stops.items()
        ]

    def undelivered_tokens(self) -> list[ViewingCredential]:
        """已发布但从未成功打开、目前仍有效的凭据（停止交付的重点对象）。"""
        delivered = {
            (event.asset, event.viewer)
            for event in self.registry.cache_events
            if event.event == "fetched"
        }
        return [
            token
            for token in self.credentials.values()
            if token.active and (token.asset_id, token.viewer) not in delivered
        ]

    # ---- 历史记录 -----------------------------------------------------

    def replay_event(self, record: CacheEventRecord) -> None:
        """录入缓存端自身已有的访问记录（交换资料里的历史日志）。"""
        self.registry.record_cache_event(record)

    def access_history(self, *, as_account: str) -> list[CacheEventRecord]:
        """摄影主管可核查全部历史观看者；其他人只能看与自己相关的记录。

        后来才加入相册的成年人不在主管名单内，因此看不到任何历史观看者。
        """
        account = self.registry.account(as_account)
        if account.kind == "staff":
            return list(self.registry.cache_events)
        return [
            event
            for event in self.registry.cache_events
            if event.viewer == as_account
        ]
