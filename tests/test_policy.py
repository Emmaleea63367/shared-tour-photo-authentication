"""观看策略逐版本判定测试。"""
import unittest

from album.model import (
    DENIAL_MISSING_CONSENT,
    DENIAL_NO_CLAIM,
    DENIAL_QUALITY_LIMIT,
    DENIAL_UNRESOLVED_SUBJECT,
    Asset,
)
from album.seed import TRIP_ID, build_registry, load_change_records
from album.service import AlbumService


class PolicyTests(unittest.TestCase):
    def setUp(self):
        self.service = AlbumService(build_registry())

    def test_a1_full_group_photo_needs_every_visible_consent(self):
        # A-1 认领 pupil-1；pupil-2 与 other-guest 均有覆盖 full 的同意。
        decision = self.service.evaluate("A-1", "IMG-A", "full")
        self.assertTrue(decision.allowed)
        self.assertEqual(
            dict(decision.consent_basis)["pupil-1"], "claim:C-1"
        )

    def test_a2_masked_ok_but_full_is_not_derived_from_it(self):
        # A-2 对 family-frame 的同意上限是 masked：遮挡版可看，高清版不能连带打开。
        masked = self.service.evaluate("A-2", "IMG-B", "masked")
        self.assertTrue(masked.allowed)
        full = self.service.evaluate("A-2", "IMG-A", "full")
        self.assertFalse(full.allowed)
        self.assertIn(DENIAL_QUALITY_LIMIT, full.denied_reasons)
        # 对外文案不出现 pupil-1 等旁人身份。
        self.assertNotIn("pupil", full.public_message)

    def test_missing_third_party_consent_blocks_and_keeps_identity_private(self):
        # 主管代表正式外部登记撤销 other-guest 同意后，A-1 不再能看高清合影。
        self.service.revoke_consent("OK-2", as_account="A-4")
        decision = self.service.evaluate("A-1", "IMG-A", "full")
        self.assertFalse(decision.allowed)
        self.assertIn(DENIAL_MISSING_CONSENT, decision.denied_reasons)
        self.assertNotIn("other-guest", decision.public_message)

    def test_roster_correction_blocks_full_but_other_crops_remain(self):
        for change in load_change_records():
            if change.action == "correct_roster":
                self.service.correct_roster(change)
        asset_a = self.service.registry.asset("IMG-A")
        self.assertEqual(asset_a.visible, ("pupil-1", "pupil-2"))
        self.assertEqual(asset_a.unresolved, ("visitor-unresolved",))
        blocked = self.service.evaluate("A-1", "IMG-A", "full")
        self.assertFalse(blocked.allowed)
        self.assertIn(DENIAL_UNRESOLVED_SUBJECT, blocked.denied_reasons)
        # 仍合法的其他裁剪/遮挡版本不整组下架。
        self.assertTrue(self.service.evaluate("A-1", "IMG-B", "masked").allowed)
        self.assertTrue(self.service.evaluate("A-1", "IMG-C", "full").allowed)

    def test_roster_history_keeps_superseded_judgment_for_supervisor(self):
        change = [item for item in load_change_records()
                  if item.action == "correct_roster"][0]
        self.service.correct_roster(change)
        asset = self.service.registry.asset("IMG-A")
        self.assertEqual(asset.roster_version, 2)
        self.assertEqual(asset.roster_history[0]["visible"],
                         ["pupil-1", "pupil-2", "other-guest"])

    def test_choose_version_returns_all_allowed_for_viewer_choice(self):
        # 同一清晰度档位有多个可交付版本时，交观看者自己选择。
        self.service.registry.register_asset(
            Asset(
                id="IMG-D", group="family-frame", trip=TRIP_ID, revision=1,
                quality="masked", visible=("pupil-1",), unresolved=(),
                file_digest="0" * 64, file_path="",
            )
        )
        choice = self.service.choose_version("A-1", "family-frame", "masked")
        self.assertTrue(choice.available)
        self.assertEqual(
            {item.asset_id for item in choice.allowed}, {"IMG-B", "IMG-D"}
        )

    def test_choose_version_does_not_silently_downgrade_to_masked(self):
        # 请求高清只评估高清版本，不会把遮挡版当作替代放出。
        choice = self.service.choose_version("A-2", "family-frame", "full")
        self.assertFalse(choice.available)
        self.assertTrue(choice.public_message)
        self.assertNotIn("pupil-1", choice.public_message)
        # 明确改要遮挡版时，遮挡版仍可正常提供。
        masked_choice = self.service.choose_version("A-2", "family-frame", "masked")
        self.assertTrue(masked_choice.available)

    def test_no_claim_means_no_viewing_even_with_order(self):
        decision = self.service.evaluate("A-3", "IMG-B", "masked")
        self.assertFalse(decision.allowed)
        self.assertIn(DENIAL_NO_CLAIM, decision.denied_reasons)

    def test_stopped_claim_denies_every_version_for_that_guardian(self):
        change = [item for item in load_change_records() if item.action == "stop"][0]
        self.service.stop_claim_by_change(change)
        for asset_id in ("IMG-A", "IMG-B"):
            decision = self.service.evaluate("A-2", asset_id, "full")
            self.assertFalse(decision.allowed)
        # 另一位监护人 A-1 不受影响。
        self.assertTrue(self.service.evaluate("A-1", "IMG-B", "masked").allowed)


class SelfServiceTests(unittest.TestCase):
    def setUp(self):
        self.service = AlbumService(build_registry())

    def test_pupil_self_claim_follows_registration_rule(self):
        claim = self.service.registration.request_claim(
            "C-6", "A-6", "pupil-3", TRIP_ID
        )
        self.assertTrue(claim.active)
        # 还没有任何含 pupil-3 的版本，因此对现有版本仍按无关系处理。
        decision = self.service.evaluate("A-6", "IMG-C", "full")
        self.assertIn(DENIAL_NO_CLAIM, decision.denied_reasons)


if __name__ == "__main__":
    unittest.main()
