"""订购资格、身份核实与认领互相独立的测试。"""
import unittest

from album.errors import AuthError, VerificationError
from album.model import IncomingChange
from album.seed import TRIP_ID, build_registry
from album.service import AlbumService


class OrderAndClaimTests(unittest.TestCase):
    def setUp(self):
        self.service = AlbumService(build_registry())

    def test_payer_can_order_and_read_billing_but_not_view(self):
        order = self.service.orders.place_order(
            "ORD-10", TRIP_ID, "single-frame", "A-3", 2
        )
        self.assertEqual(order.payer, "A-3")
        billing = self.service.orders.billing("A-3")
        self.assertEqual({item.id for item in billing}, {"ORD-9", "ORD-10"})
        # 账务里没有任何观看授权，付款人直接阅片仍被拒。
        decision = self.service.evaluate("A-3", "IMG-C", "full")
        self.assertFalse(decision.allowed)

    def test_order_number_cannot_enroll_another_child(self):
        with self.assertRaises(VerificationError):
            self.service.registration.request_claim(
                "C-X", "A-3", "pupil-1", TRIP_ID, order_id="ORD-9"
            )

    def test_adjacent_position_cannot_enroll_another_child(self):
        with self.assertRaises(VerificationError):
            self.service.registration.request_claim(
                "C-X", "A-1", "pupil-2", TRIP_ID,
                adjacent_subjects=("pupil-2",),
            )

    def test_claim_requires_school_attestation(self):
        # A-5 有报名方存证，可以独立认领 pupil-1（与 A-1 是两位监护人）。
        claim = self.service.registration.request_claim(
            "C-5", "A-5", "pupil-1", TRIP_ID
        )
        self.assertEqual(claim.attestation, "AT-5")
        # 没有存证的关系不能认领。
        with self.assertRaises(VerificationError):
            self.service.registration.request_claim(
                "C-X", "A-7", "pupil-1", TRIP_ID
            )

    def test_repeated_claim_is_idempotent(self):
        first = self.service.registration.request_claim(
            "C-5", "A-5", "pupil-1", TRIP_ID
        )
        second = self.service.registration.request_claim(
            "C-5", "A-5", "pupil-1", TRIP_ID
        )
        self.assertEqual(first.id, second.id)

    def test_each_guardian_can_be_stopped_separately(self):
        self.service.registration.request_claim("C-5", "A-5", "pupil-1", TRIP_ID)
        change = IncomingChange("H-5", "school", "C-5", "stop", 561, None)
        self.service.stop_claim_by_change(change)
        self.assertEqual(self.service.registry.claims["C-5"].status, "stopped")
        # A-5 停了，A-1 的代办仍然有效。
        self.assertTrue(
            self.service.evaluate("A-1", "IMG-C", "full").allowed
        )
        self.assertFalse(
            self.service.evaluate("A-5", "IMG-C", "full").allowed
        )

    def test_only_school_can_stop_claim(self):
        with self.assertRaises(AuthError):
            self.service.registration.stop_claim("C-1", as_authority="studio")

    def test_consent_scope_must_name_viewer_group_and_quality(self):
        # 没有覆盖 A-5 的同意时，A-5 看合影缺第三方同意。
        self.service.registration.request_claim("C-5", "A-5", "pupil-1", TRIP_ID)
        decision = self.service.evaluate("A-5", "IMG-B", "masked")
        self.assertFalse(decision.allowed)
        # 补登记范围明确的同意（允许 A-5 看 family-frame，最高 masked）。
        self.service.consents.grant(
            "OK-5", "pupil-2", "A-5", "family-frame", "masked", granted_by="A-2"
        )
        decision = self.service.evaluate("A-5", "IMG-B", "masked")
        self.assertTrue(decision.allowed)


if __name__ == "__main__":
    unittest.main()
