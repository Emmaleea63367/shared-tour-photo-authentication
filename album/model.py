"""领域模型与判定数据结构。

所有身份都是演练编号（如 ``pupil-1``），不含真实个人信息。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from hashlib import sha256
from typing import Optional


# 清晰度从低到高：遮挡版 -> 缩略预览 -> 高清成片。
QUALITIES = ("masked", "preview", "full")
QUALITY_RANK = {name: index for index, name in enumerate(QUALITIES)}


def quality_rank(quality: str) -> int:
    """返回清晰度序号，未知清晰度直接报错，避免静默放行。"""
    if quality not in QUALITY_RANK:
        raise ValueError(f"未知清晰度: {quality}")
    return QUALITY_RANK[quality]


def quality_within(requested: str, ceiling: str) -> bool:
    """``requested`` 是否不超过授权上限 ``ceiling``。"""
    return quality_rank(requested) <= quality_rank(ceiling)


# 拒绝原因供主管核查使用；对外另用 PUBLIC_DENIAL_REASONS 的中性说明。
DENIAL_NO_CLAIM = "no_viewing_claim"
DENIAL_CLAIM_STOPPED = "viewing_claim_stopped"
DENIAL_QUALITY_LIMIT = "quality_above_authorization"
DENIAL_UNRESOLVED_SUBJECT = "unresolved_depicted_subject"
DENIAL_MISSING_CONSENT = "missing_consent"
DENIAL_ASSET_WITHDRAWN = "version_withdrawn"

PUBLIC_DENIAL_REASONS = {
    DENIAL_NO_CLAIM: "当前身份没有适用的阅片资格，无法提供该版本。",
    DENIAL_CLAIM_STOPPED: "该项阅片资格已停止，无法提供该版本。",
    DENIAL_QUALITY_LIMIT: "该清晰度超出已获准范围，仅可尝试已授权的较低清晰度版本。",
    DENIAL_UNRESOLVED_SUBJECT: "该版本含尚未核清的入镜对象，暂无可提供的版本。",
    DENIAL_MISSING_CONSENT: "该版本仍有可辨认对象的阅览同意缺失，暂无可提供的版本。",
    DENIAL_ASSET_WITHDRAWN: "该版本已停止交付。",
}

# 仅向本人/主管说明“资格已停”的中性措辞，不暴露旁人身份。
PUBLIC_FALLBACK = "当前无法提供不暴露旁人身份的版本。"


class Clock:
    """按营业日零点起算的分钟时钟，供整套服务共用。"""

    def __init__(self, now: int = 0):
        self._now = now

    @property
    def now(self) -> int:
        return self._now

    def advance(self, minutes: int) -> int:
        if minutes < 0:
            raise ValueError("时间不能倒流")
        self._now += minutes
        return self._now


@dataclass(frozen=True)
class Person:
    """入镜对象（学员或其他人员）的登记条目。"""

    id: str
    kind: str = "pupil"  # pupil / guest / staff
    display_name: str = ""
    age: Optional[int] = None
    # 既定登记规则下，学员可否按本人规则办理本人阅片。
    self_service: bool = False
    resolved: bool = True


@dataclass(frozen=True)
class Account:
    """预先核过的具名账户。kind: guardian / pupil / payer / staff。"""

    id: str
    kind: str
    subject: str
    source: str


@dataclass(frozen=True)
class Attestation:
    """报名方出具的关系存证（不含任何影像或人脸信息）。"""

    id: str
    account: str
    depicted: str
    trip: str
    relation: str  # guardian / self
    source: str
    at: int


@dataclass
class Claim:
    """阅片认领：账户对某次行程中某个入镜对象的观看资格。"""

    id: str
    account: str
    depicted: str
    trip: str
    status: str = "active"  # active / stopped
    attestation: str = ""
    created_at: int = 0
    stopped_at: Optional[int] = None

    @property
    def active(self) -> bool:
        return self.status == "active"


@dataclass(frozen=True)
class Consent:
    """阅览同意：某入镜对象允许某观众在某成片组内看到的最高清晰度。"""

    id: str
    depicted: str
    viewer: str
    group: str
    maximum_quality: str
    status: str = "active"  # active / revoked
    granted_by: str = ""
    granted_at: int = 0
    revoked_at: Optional[int] = None

    @property
    def active(self) -> bool:
        return self.status == "active"


@dataclass(frozen=True)
class Order:
    """相册订购订单。订购与阅片是两条线，订单不产生观看资格。"""

    id: str
    trip: str
    group: str
    payer: str
    albums: int
    at: int


@dataclass
class Asset:
    """一个实际可提供的图像版本（裁剪或遮挡不同，各自有指纹与入镜清单）。"""

    id: str
    group: str
    trip: str
    revision: int
    quality: str
    visible: tuple[str, ...]          # 已核清、该版本仍可辨认的对象
    unresolved: tuple[str, ...]       # 该版本中尚未核清的入镜对象
    file_digest: str
    file_path: str = ""
    roster_version: int = 1
    roster_history: tuple[dict, ...] = field(default_factory=tuple)
    withdrawn: bool = False


@dataclass(frozen=True)
class IncomingChange:
    """外部报入的更正/变更。authority: studio / school。"""

    id: str
    authority: str
    target: str
    action: str
    at: int
    detail: object = None


@dataclass(frozen=True)
class CacheEventRecord:
    """缓存端自身的访问记录（published / fetched / stopped / revoked）。"""

    id: str
    asset: str
    viewer: str
    at: int
    event: str
    endpoint: str
    reason: str = ""


@dataclass(frozen=True)
class Decision:
    """一次观看判定的完整结果。

    allowed 为 True 时才允许交付；denied_reasons 面向主管，含具体缺项；
    public_message 面向观看者，绝不暴露旁人身份。
    """

    allowed: bool
    viewer: str
    asset_id: str
    requested_quality: str
    denied_reasons: tuple[str, ...] = ()
    # 每个可辨认对象实际命中的同意编号，或缺失原因，供主管核查。
    consent_basis: tuple[tuple[str, str], ...] = ()
    claim_id: str = ""
    public_message: str = ""

    def basis(self) -> dict:
        """判定依据。缓存凭据绑定该依据，入镜关系补正后旧依据自然失效。"""
        return {
            "viewer": self.viewer,
            "asset": self.asset_id,
            "requested_quality": self.requested_quality,
            "allowed": self.allowed,
            "denied_reasons": list(self.denied_reasons),
            "consent_basis": [list(item) for item in self.consent_basis],
            "claim_id": self.claim_id,
        }

    def basis_hash(self) -> str:
        raw = repr(self.basis()).encode("utf-8")
        return sha256(raw).hexdigest()
