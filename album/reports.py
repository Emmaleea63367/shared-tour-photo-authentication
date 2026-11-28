"""摄影主管核查视图。

主管能补登素材、处理身份纠正，并看到：

* 具体哪一版还缺谁的同意、哪个入镜对象尚未核清；
* 哪个缓存端还有未落实的停止交付；
* 完整的历史访问记录（含被撤销、被停止的凭据痕迹）。

普通账户不经过本视图，对外拒绝信息由策略引擎生成中性文案。
"""
from __future__ import annotations

from .errors import AuthError


class SupervisorReport:
    def __init__(self, service):
        self.service = service
        self.registry = service.registry

    def _require_staff(self, account_id: str) -> None:
        account = self.registry.account(account_id)
        if account.kind != "staff":
            raise AuthError("只有摄影主管可以查看核查视图")

    def unresolved_versions(self, *, as_account: str) -> list[dict]:
        """仍含未核清入镜对象的版本。"""
        self._require_staff(as_account)
        return [
            {
                "asset": asset.id,
                "group": asset.group,
                "quality": asset.quality,
                "roster_version": asset.roster_version,
                "unresolved": list(asset.unresolved),
            }
            for asset in self.registry.assets.values()
            if asset.unresolved
        ]

    def authorization_matrix(self, *, as_account: str) -> list[dict]:
        """每个版本 × 每个有认领资格的账户的当前判定和具体缺项。"""
        self._require_staff(as_account)
        rows = []
        viewer_ids = sorted(
            {
                claim.account
                for claim in self.registry.claims.values()
            }
        )
        for asset in self.registry.assets.values():
            for viewer in viewer_ids:
                decision = self.service.evaluate(viewer, asset.id, asset.quality)
                rows.append(
                    {
                        "asset": asset.id,
                        "group": asset.group,
                        "quality": asset.quality,
                        "viewer": viewer,
                        "allowed": decision.allowed,
                        "denied_reasons": list(decision.denied_reasons),
                        "consent_basis": [list(item) for item in decision.consent_basis],
                        "withdrawn": asset.withdrawn,
                    }
                )
        return rows

    def unfulfilled_stops(self, *, as_account: str) -> list[dict]:
        self._require_staff(as_account)
        return self.service.cache.unfulfilled_stops()

    def roster_changes(self, *, as_account: str) -> list[dict]:
        """入镜关系补正履历：旧判断保留在每个版本的 roster_history 中。"""
        self._require_staff(as_account)
        return [
            {
                "asset": asset.id,
                "roster_version": asset.roster_version,
                "history": list(asset.roster_history),
                "visible": list(asset.visible),
                "unresolved": list(asset.unresolved),
            }
            for asset in self.registry.assets.values()
            if asset.roster_history
        ]

    def access_history(self, *, as_account: str):
        # 身份隔离在 CacheService 内完成，这里只转调。
        return self.service.cache.access_history(as_account=as_account)
