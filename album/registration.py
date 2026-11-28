"""身份核实与阅片资格认领。

报名方（研学报名处）负责核实“账户 ↔ 入镜对象 ↔ 行程”的关系，本系统不做脸部识别。
只有持有报名方有效存证时，账户才能以自己的身份认领阅片资格。
付款人身份本身不产生任何认领资格；订单号、照片相邻位置也不能作为认领依据。
"""
from __future__ import annotations

from .errors import AuthError, VerificationError
from .model import Attestation, Claim
from .registry import Registry


class RegistrationService:
    def __init__(self, registry: Registry):
        self.registry = registry

    # ---- 报名方写入关系存证 -------------------------------------------

    def attest_relation(
        self,
        attestation_id: str,
        account_id: str,
        depicted: str,
        trip: str,
        relation: str,
        *,
        as_authority: str,
    ) -> Attestation:
        """报名方登记关系存证（代办监护关系或学员本人关系）。"""
        if as_authority != "school":
            raise AuthError("只有研学报名方可以登记关系存证")
        account = self.registry.account(account_id)
        person = self.registry.people.get(depicted)
        if person is None:
            raise VerificationError("入镜对象尚未在报名名册中")
        if relation == "self":
            if account.kind != "pupil" or account.subject != depicted:
                raise VerificationError("本人阅片只能由学员本人账户办理")
            if not person.self_service:
                raise VerificationError("该学员不符合既定登记规则的本人阅片条件")
        elif relation == "guardian":
            if account.kind not in ("guardian",):
                raise VerificationError("代办阅片仅限已核实的监护人账户")
        else:
            raise VerificationError(f"未知关系类型: {relation}")
        attestation = Attestation(
            id=attestation_id,
            account=account_id,
            depicted=depicted,
            trip=trip,
            relation=relation,
            source=as_authority,
            at=self.registry.clock.now,
        )
        self.registry.add_attestation(attestation)
        return attestation

    # ---- 家长/学员以自己的身份认领 -------------------------------------

    def request_claim(
        self,
        claim_id: str,
        account_id: str,
        depicted: str,
        trip: str,
        *,
        order_id: str = "",
        adjacent_subjects=(),
    ) -> Claim:
        """认领某次行程中某入镜对象的阅片资格。

        明确拒绝两类越权依据：
        * 仅凭订单号（付款人替全组下单不代表可看别家孩子）；
        * 照片里相邻位置（同框不能推出认领关系）。
        """
        account = self.registry.account(account_id)
        if account.kind == "payer":
            raise VerificationError("付款人身份不附带阅片资格，请先完成报名方关系核实")
        if account.kind == "staff":
            raise VerificationError("工作人员账户不办理家长阅片认领")
        if order_id:
            order = self.registry.orders.get(order_id)
            if order is not None and order.payer == account_id and order.trip == trip:
                raise VerificationError("订单只能证明付款，不能把同组其他孩子纳入认领")
        if adjacent_subjects:
            raise VerificationError("照片相邻位置不是身份关系依据，不能据此认领")
        attestations = self.registry.active_attestations(account_id, depicted, trip)
        if not attestations:
            raise VerificationError("报名方关系核实未通过，缺少有效关系存证")
        # 已存在有效认领时按幂等处理，家长可再次办理本人/代办阅片。
        existing = self.registry.active_claims(account_id, depicted, trip)
        if existing:
            return existing[0]
        claim = Claim(
            id=claim_id,
            account=account_id,
            depicted=depicted,
            trip=trip,
            attestation=attestations[0].id,
            created_at=self.registry.clock.now,
        )
        self.registry.add_claim(claim)
        return claim

    # ---- 报名方分别停止多位监护人的代办权 -------------------------------

    def stop_claim(self, claim_id: str, *, as_authority: str) -> Claim:
        if as_authority != "school":
            raise AuthError("只有研学报名方可以停止代办/认领资格")
        claim = self.registry.claims.get(claim_id)
        if claim is None:
            raise KeyError(claim_id)
        stopped = Claim(
            id=claim.id,
            account=claim.account,
            depicted=claim.depicted,
            trip=claim.trip,
            status="stopped",
            attestation=claim.attestation,
            created_at=claim.created_at,
            stopped_at=self.registry.clock.now,
        )
        self.registry.add_claim(stopped)
        return stopped
