"""团体相册阅片台。

本包只用合成编号、合成色块和入镜标签演练阅片授权，不接真实图像或人脸数据，
系统内也不做脸部识别；可辨认对象完全以工作室登记的入镜记录为准。

三条互相独立的主线：

* 订购资格：``album.orders`` —— 付款人能下单、查账务，不自动获得阅片资格；
* 身份核实：``album.registration`` —— 报名方核实关系后，账户才能认领阅片资格；
* 观看权：``album.policy`` / ``album.consent`` —— 逐版本核对入镜对象、同意和清晰度。
"""

from .model import (
    QUALITIES,
    Account,
    Asset,
    Attestation,
    CacheEventRecord,
    Claim,
    Clock,
    Consent,
    Decision,
    IncomingChange,
    Order,
    Person,
    quality_rank,
    quality_within,
)
from .registry import Registry
from .service import AlbumService

__all__ = [
    "QUALITIES",
    "Account",
    "AlbumService",
    "Asset",
    "Attestation",
    "CacheEventRecord",
    "Claim",
    "Clock",
    "Consent",
    "Decision",
    "IncomingChange",
    "Order",
    "Person",
    "Registry",
    "quality_rank",
    "quality_within",
]
