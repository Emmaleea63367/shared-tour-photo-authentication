"""主管核查视图与合成图块交付测试。"""
import tempfile
import unittest
from pathlib import Path

from album.errors import AuthError
from album.seed import build_registry, load_change_records
from album.service import AlbumService


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.service = AlbumService(build_registry())

    def test_supervisor_sees_exact_missing_authorizations(self):
        matrix = self.service.reports.authorization_matrix(as_account="A-4")
        a2_full = next(
            row for row in matrix
            if row["asset"] == "IMG-A" and row["viewer"] == "A-2"
        )
        self.assertFalse(a2_full["allowed"])
        self.assertIn("quality_above_authorization", a2_full["denied_reasons"])

    def test_unresolved_versions_reported_after_correction(self):
        change = [item for item in load_change_records()
                  if item.action == "correct_roster"][0]
        self.service.correct_roster(change)
        rows = self.service.reports.unresolved_versions(as_account="A-4")
        self.assertEqual([row["asset"] for row in rows], ["IMG-A"])
        self.assertEqual(rows[0]["unresolved"], ["visitor-unresolved"])

    def test_reports_are_staff_only(self):
        with self.assertRaises(AuthError):
            self.service.reports.authorization_matrix(as_account="A-1")

    def test_roster_change_report_keeps_supervisor_trail(self):
        change = [item for item in load_change_records()
                  if item.action == "correct_roster"][0]
        self.service.apply_change(change)
        report = self.service.reports.roster_changes(as_account="A-4")
        self.assertEqual(report[0]["asset"], "IMG-A")
        self.assertEqual(report[0]["history"][0]["roster_version"], 1)


class TileDeliveryTests(unittest.TestCase):
    def setUp(self):
        self.service = AlbumService(build_registry())
        self.service.cache.register_endpoint("cache-north", "北端缓存")

    def test_allowed_version_delivers_tile_and_scoped_labels(self):
        token = self.service.publish("A-2", "IMG-B", "masked", "cache-north")
        with tempfile.TemporaryDirectory() as tmp:
            delivery = self.service.deliver(token.token, Path(tmp))
            png = delivery.image_path.read_bytes()
            self.assertTrue(png.startswith(b"\x89PNG\r\n\x1a\n"))
            import json

            labels = json.loads(delivery.label_path.read_text(encoding="utf-8"))
            self.assertEqual(labels["asset"], "IMG-B")
            # 侧车只出现 A-2 获准看到的对象，不含其他家庭孩子之外的任何身份线索。
            self.assertEqual(set(labels["allowed_subjects"]), {"pupil-1", "pupil-2"})
            self.assertNotIn("unresolved", json.dumps(labels))

    def test_delivery_refused_after_permission_revoked(self):
        token = self.service.publish("A-1", "IMG-A", "full", "cache-north")
        change = [item for item in load_change_records()
                  if item.action == "correct_roster"][0]
        self.service.correct_roster(change)
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(AuthError):
                self.service.deliver(token.token, Path(tmp))
            self.assertEqual(list(Path(tmp).glob("*")), [])


if __name__ == "__main__":
    unittest.main()
