"""观看策略：选择实际可观看版本时逐人、逐版本、逐清晰度判定。

核心规则：

* 系统不做脸部识别，可辨认对象完全取工作室登记的 ``visible``/``unresolved``；
* 观看者必须对行程内至少一名入镜对象持有有效认领，且该对象确在本版可辨认；
* 本版中每一个*其他*可辨认的人，都必须有指向当前观看者、覆盖本成片组、
  清晰度上限不低于本版的有效同意；
* 尚有未核清入镜对象时一律不出图，只返回不暴露旁人身份的中性状态；
* 带遮挡合影可看，绝不自动推出同组高清图可看——每个版本独立判定。
"""
from __future__ import annotations

from dataclasses import dataclass

from .model import (
    DENIAL_ASSET_WITHDRAWN,
    DENIAL_CLAIM_STOPPED,
    DENIAL_MISSING_CONSENT,
    DENIAL_NO_CLAIM,
    DENIAL_QUALITY_LIMIT,
    DENIAL_UNRESOLVED_SUBJECT,
    PUBLIC_DENIAL_REASONS,
    PUBLIC_FALLBACK,
    Decision,
    quality_rank,
    quality_within,
)
from .registry import Registry


@dataclass(frozen=True)
class VersionChoice:
    """一次选版结果：allowed 为空时只携带对外中性说明。"""

    viewer: str
    group: str
    requested_quality: str
    allowed: tuple[Decision, ...]
    public_message: str

    @property
    def available(self) -> bool:
        return bool(self.allowed)


class PolicyEngine:
    def __init__(self, registry: Registry):
        self.registry = registry

    def evaluate(self, viewer: str, asset_id: str, requested_quality: str) -> Decision:
        """对单个版本做一次完整判定。每次调用都按当前登记实时重算。"""
        asset = self.registry.asset(asset_id)
        account = self.registry.accounts.get(viewer)
        denied: list[str] = []
        basis: list[tuple[str, str]] = []
        claim_id = ""

        if account is None:
            denied.append(DENIAL_NO_CLAIM)
        if asset.withdrawn:
            denied.append(DENIAL_ASSET_WITHDRAWN)
        if quality_rank(asset.quality) > quality_rank(requested_quality):
            # 本版比请求的清晰度更高，不在本次候选内。
            denied.append(DENIAL_QUALITY_LIMIT)

        # 观看者在该行程持有的全部有效认领。
        viewer_claims = [
            item
            for item in self.registry.claims.values()
            if item.account == viewer and item.trip == asset.trip and item.active
        ]
        claimed_subjects = {item.depicted: item for item in viewer_claims}
        if account is not None and not viewer_claims:
            stopped_exists = any(
                item.account == viewer and item.trip == asset.trip
                for item in self.registry.claims.values()
            )
            denied.append(DENIAL_CLAIM_STOPPED if stopped_exists else DENIAL_NO_CLAIM)

        # 本版必须确有观看者认领范围内的对象，否则同框也与观看者无关。
        has_subject_in_frame = any(
            subject in claimed_subjects for subject in asset.visible
        )
        if account is not None and not has_subject_in_frame:
            if DENIAL_NO_CLAIM not in denied and DENIAL_CLAIM_STOPPED not in denied:
                denied.append(DENIAL_NO_CLAIM)

        # 未核清对象优先阻断：不能借任何标签暴露其身份。
        if asset.unresolved:
            denied.append(DENIAL_UNRESOLVED_SUBJECT)

        # 只有认领确实覆盖本版某个入镜对象时，才继续核对其他可辨认者的同意；
        # 对没有有效资格的观看者不暴露“还有别人、缺同意”这类旁证。
        if account is not None and has_subject_in_frame:
            for subject in asset.visible:
                if subject in claimed_subjects:
                    claim = claimed_subjects[subject]
                    claim_id = claim_id or claim.id
                    basis.append((subject, f"claim:{claim.id}"))
                    continue
                consents = self.registry.active_consents(subject, viewer, asset.group)
                valid = [
                    item
                    for item in consents
                    if quality_within(asset.quality, item.maximum_quality)
                ]
                if not consents:
                    denied.append(DENIAL_MISSING_CONSENT)
                    basis.append((subject, DENIAL_MISSING_CONSENT))
                elif not valid:
                    denied.append(DENIAL_QUALITY_LIMIT)
                    basis.append((subject, DENIAL_QUALITY_LIMIT))
                else:
                    # 同一对象多条同意时取最严格仍满足的一条，保证可解释。
                    chosen = sorted(
                        valid, key=lambda item: quality_rank(item.maximum_quality)
                    )[0]
                    basis.append((subject, f"consent:{chosen.id}"))

        allowed = not denied
        message = "" if allowed else self._public_message(denied)
        return Decision(
            allowed=allowed,
            viewer=viewer,
            asset_id=asset.id,
            requested_quality=requested_quality,
            denied_reasons=tuple(dict.fromkeys(denied)),
            consent_basis=tuple(basis),
            claim_id=claim_id,
            public_message=message,
        )

    def choose_version(self, viewer: str, group: str, requested_quality: str) -> VersionChoice:
        """在成片组内挑出满足请求清晰度且当前可交付的版本。

        清晰度按请求档位精确匹配：请求高清只评估高清版本，绝不把遮挡版当作
        高清的替代品静默放出；多个版本同时满足时原样交观看者选择。一个都
        不能交付时只给中性状态，不说明具体缺哪位旁人的同意。
        """
        candidates = [
            asset
            for asset in self.registry.assets_of_group(group)
            if asset.quality == requested_quality
        ]
        decisions = [
            self.evaluate(viewer, asset.id, requested_quality) for asset in candidates
        ]
        allowed = tuple(item for item in decisions if item.allowed)
        if allowed:
            return VersionChoice(viewer, group, requested_quality, allowed, "")
        # 对外只给不暴露旁人身份的状态；主管可另查每条 Decision 的 denied_reasons。
        reasons = {reason for item in decisions for reason in item.denied_reasons}
        message = self._public_message(reasons)
        return VersionChoice(viewer, group, requested_quality, (), message)

    @staticmethod
    def _public_message(reasons) -> str:
        priority = [
            DENIAL_UNRESOLVED_SUBJECT,
            DENIAL_MISSING_CONSENT,
            DENIAL_QUALITY_LIMIT,
            DENIAL_CLAIM_STOPPED,
            DENIAL_NO_CLAIM,
            DENIAL_ASSET_WITHDRAWN,
        ]
        for reason in priority:
            if reason in reasons:
                return PUBLIC_DENIAL_REASONS[reason]
        return PUBLIC_FALLBACK
