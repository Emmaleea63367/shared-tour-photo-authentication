"""缓存凭据失效、停止交付闭环与历史记录隔离测试。"""
import unittest

from album.errors import AuthError
from album.seed import (
    build_registry,
    load_cache_event_records,
    load_change_records,
)
from album.service import AlbumService


class CacheTests(unittest.TestCase):
    def setUp(self):
        self.service = AlbumService(build_registry())
        self.service.cache.register_endpoint("cache-north", "北端缓存")
        self.service.cache.register_endpoint("cache-south", "南端缓存")

    def test_credential_revalidated_after_roster_correction(self):
        token = self.service.publish("A-1", "IMG-A", "full", "cache-north")
        self.assertTrue(token.active)
        change = [item for item in load_change_records()
                  if item.action == "correct_roster"][0]
        self.service.correct_roster(change)
        with self.assertRaises(AuthError):
            self.service.open(token.token)
        self.assertFalse(self.service.cache.credentials[token.token].active)

    def test_stopped_claim_withdraws_unfetched_link(self):
        # L-3：IMG-B 已投到南端给 A-2，但从未 fetched。
        self.service.cache.replay_event(
            next(item for item in load_cache_event_records() if item.id == "L-3")
        )
        token = self.service.publish("A-2", "IMG-B", "masked", "cache-south")
        change = [item for item in load_change_records() if item.action == "stop"][0]
        self.service.stop_claim_by_change(change)
        # 停止指令已下发且凭据失效，但端上尚未确认落实。
        self.assertFalse(token.active)
        pending = self.service.cache.unfulfilled_stops()
        self.assertTrue(
            any(item["endpoint"] == "cache-south" and item["asset"] == "IMG-B"
                and item["viewer"] == "A-2" for item in pending)
        )
        # 仍未领取的图片必须停止交付：open 被拒。
        with self.assertRaises(AuthError):
            self.service.open(token.token)
        # 端上确认后，主管视图里不再有未落实项。
        self.service.cache.acknowledge_stop("cache-south", "IMG-B", "A-2")
        self.assertEqual(
            [item for item in self.service.cache.unfulfilled_stops()
             if item["endpoint"] == "cache-south"],
            [],
        )

    def test_historical_delivery_remains_auditable_to_supervisor_only(self):
        for record in load_cache_event_records():
            self.service.cache.replay_event(record)
        history = self.service.cache.access_history(as_account="A-4")
        self.assertEqual({event.id for event in history},
                         {"L-1", "L-2", "L-3"})
        # 后来才加入相册的成年人看不到任何历史观看者。
        own = self.service.cache.access_history(as_account="A-7")
        self.assertEqual(own, [])
        # 普通监护人只能看到与自己相关的记录。
        a1_history = self.service.cache.access_history(as_account="A-1")
        self.assertTrue(all(event.viewer == "A-1" for event in a1_history))

    def test_revoked_history_still_listed_after_permission_loss(self):
        token = self.service.publish("A-1", "IMG-A", "full", "cache-north")
        # 凭据曾按补正前的判断成功打开过。
        self.service.open(token.token)
        change = [item for item in load_change_records()
                  if item.action == "correct_roster"][0]
        self.service.correct_roster(change)
        # 补正后再次打开：旧凭据沿用不了被否定的判断，被当场撤销。
        with self.assertRaises(AuthError):
            self.service.open(token.token)
        events = self.service.cache.access_history(as_account="A-4")
        self.assertIn("revoked", {event.event for event in events})
        self.assertFalse(self.service.cache.credentials[token.token].active)

    def test_undelivered_tokens_are_reported(self):
        token = self.service.publish("A-2", "IMG-B", "masked", "cache-south")
        undelivered = self.service.cache.undelivered_tokens()
        self.assertIn(token.token, {item.token for item in undelivered})

    def test_old_credential_cannot_reuse_superseded_judgment(self):
        # 补正前发布并打开过 IMG-A；补正后同一条凭据重判失败、当场撤销。
        token = self.service.publish("A-1", "IMG-A", "full", "cache-north")
        self.service.open(token.token)
        self.assertTrue(token.active)
        change = next(item for item in load_change_records()
                      if item.action == "correct_roster")
        self.service.correct_roster(change)
        # 扫描阶段不提前吊销已打开过的凭据，保留到 open 时按当前登记否定。
        self.assertTrue(token.active)
        with self.assertRaises(AuthError):
            self.service.open(token.token)
        self.assertFalse(token.active)
        self.assertIn("unresolved_depicted_subject", token.revoked_reason)


class ChangeApplicationTests(unittest.TestCase):
    def test_apply_change_dispatches_by_authority_and_action(self):
        service = AlbumService(build_registry())
        applied = [service.apply_change(change) for change in load_change_records()]
        self.assertEqual(applied, ["correct_roster", "stop"])
        self.assertEqual(len(service.registry.changes), 2)


if __name__ == "__main__":
    unittest.main()
