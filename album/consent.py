"""阅览同意登记。

同意必须说清三件事：*允许谁看*（viewer）、*适用哪个成片范围*（group）、
*清晰程度*（maximum_quality）。学员本人的同意由其监护人（或具备代办资格者）代为登记。
同意与代办资格相互独立：停止某一位监护人的代办，不自动撤销已正式登记的同意。
"""
from __future__ import annotations

from .errors import AuthError
from .model import Consent
from .registry import Registry


class ConsentService:
    def __init__(self, registry: Registry):
        self.registry = registry

    def grant(
        self,
        consent_id: str,
        depicted: str,
        viewer: str,
        group: str,
        maximum_quality: str,
        *,
        granted_by: str,
    ) -> Consent:
        """登记一条正式阅览同意。

        granted_by 为本人账户，或对该学员仍有有效代办认领的监护人账户。
        """
        person = self.registry.people.get(depicted)
        if person is None:
            raise AuthError("入镜对象未登记，不能登记同意")
        viewer_account = self.registry.accounts.get(viewer)
        if viewer_account is None:
            raise AuthError("观众账户不存在")
        trip = self.registry.trip_of_group(group)
        if trip is None:
            raise AuthError("成片组尚未登记")
        if person.kind == "pupil" and not person.self_service:
            allowed = self._can_act_for(granted_by, depicted, trip)
            if not allowed:
                raise AuthError("该学员的同意只能由具备有效代办资格的监护人登记")
        else:
            subject_account = self._account_for_subject(depicted)
            if subject_account is None or subject_account != granted_by:
                raise AuthError("本人同意必须由本人账户登记")
        consent = Consent(
            id=consent_id,
            depicted=depicted,
            viewer=viewer,
            group=group,
            maximum_quality=maximum_quality,
            granted_by=granted_by,
            granted_at=self.registry.clock.now,
        )
        self.registry.add_consent(consent)
        return consent

    def revoke(self, consent_id: str, *, as_account: str) -> Consent:
        """撤销同意。原登记人、仍具代办资格者，或代表正式外部登记的主管可撤销。

        撤销后立即影响后续每一次判定。
        """
        current = self.registry.consents.get(consent_id)
        if current is None:
            raise KeyError(consent_id)
        person = self.registry.people[current.depicted]
        trip = self.registry.trip_of_group(current.group)
        actor = self.registry.accounts.get(as_account)
        is_staff = actor is not None and actor.kind == "staff"
        if not (
            current.granted_by == as_account
            or self._can_act_for(as_account, current.depicted, trip)
            or (is_staff and current.granted_by == "external-registration")
        ):
            raise AuthError("无权撤销该同意")
        revoked = Consent(
            id=current.id,
            depicted=current.depicted,
            viewer=current.viewer,
            group=current.group,
            maximum_quality=current.maximum_quality,
            status="revoked",
            granted_by=current.granted_by,
            granted_at=current.granted_at,
            revoked_at=self.registry.clock.now,
        )
        self.registry.consents[consent_id] = revoked
        return revoked

    def _can_act_for(self, account_id: str, depicted: str, trip: str) -> bool:
        return bool(self.registry.active_claims(account_id, depicted, trip))

    def _account_for_subject(self, subject: str) -> str | None:
        for account in self.registry.accounts.values():
            if account.subject == subject and account.kind in ("pupil", "guest", "staff"):
                return account.id
        return None
