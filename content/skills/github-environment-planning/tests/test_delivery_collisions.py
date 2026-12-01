import hashlib
from pathlib import Path
import sqlite3
import sys
import tempfile
import threading
import unittest

PATH = Path(__file__).resolve().parents[1] / 'assets/release-protection'
sys.path.insert(0, str(PATH))
import app_host


class DeliveryCollisionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = str(Path(self.temp.name) / 'queue.sqlite')
        self.store = app_host.Store.initialize_fresh_offline(
            self.path, operator_attests_new_and_reviewed=True)

    def enqueue(self, delivery='a', raw=b'one', signature='sig', event='event', run=42):
        return self.store.enqueue(delivery, raw, signature, event, 101, run)

    def test_exact_replays_are_deduplicated(self):
        self.assertTrue(self.enqueue())
        self.assertFalse(self.enqueue())
        self.assertEqual(self.store.claim()[:2], ('a', b'one'))
        self.assertIsNone(self.store.claim())

    def test_unrecorded_delivery_id_is_not_acknowledged_as_a_duplicate(self):
        # Acknowledge neither the new ID nor its content until that association
        # has been recorded. The conflict does not create a quarantine record.
        self.assertTrue(self.enqueue(delivery='a', raw=b'one'))
        with self.assertRaisesRegex(app_host.HostError, 'Conflicting delivery identity'):
            self.enqueue(delivery='b', raw=b'one')
        self.assertTrue(self.enqueue(delivery='b', raw=b'two', run=43))
        with sqlite3.connect(self.path) as db:
            self.assertEqual(db.execute('SELECT delivery, body, target FROM deliveries ORDER BY rowid').fetchall(),
                             [('a', b'one', '[101,42]'), ('b', b'two', '[101,43]')])

    def test_reused_delivery_requires_exact_content_and_target(self):
        variants = (
            {'raw': b'two'}, {'signature': 'different'},
            {'event': 'other'}, {'run': 43},
        )
        self.assertTrue(self.enqueue())
        for variant in variants:
            with self.subTest(variant=variant):
                with self.assertRaisesRegex(app_host.HostError, 'Conflicting delivery identity'):
                    self.enqueue(**variant)
        with sqlite3.connect(self.path) as db:
            self.assertEqual(db.execute('SELECT delivery, body, target FROM deliveries').fetchall(),
                             [('a', b'one', '[101,42]')])

    def test_digest_collision_cannot_discard_different_payload(self):
        self.assertTrue(self.enqueue())
        incoming_digest = hashlib.sha256(b'two').hexdigest()
        # Emulate a collision or corrupt stored digest without changing the
        # payload. Digest equality alone must not classify this as a replay.
        with sqlite3.connect(self.path) as db:
            db.execute('UPDATE deliveries SET digest=? WHERE delivery=?', (incoming_digest, 'a'))
        with self.assertRaisesRegex(app_host.HostError, 'Conflicting delivery identity'):
            self.enqueue(delivery='b', raw=b'two')
        with sqlite3.connect(self.path) as db:
            self.assertEqual(db.execute('SELECT delivery, body FROM deliveries').fetchall(), [('a', b'one')])

    def test_delivery_and_digest_pointing_at_different_rows_is_a_conflict(self):
        self.assertTrue(self.enqueue())
        self.assertTrue(self.enqueue(delivery='b', raw=b'two', run=43))
        with self.assertRaisesRegex(app_host.HostError, 'Conflicting delivery identity'):
            self.enqueue(delivery='a', raw=b'two', run=43)
        with sqlite3.connect(self.path) as db:
            self.assertEqual(db.execute('SELECT count(*) FROM deliveries').fetchone(), (2,))

    def test_concurrent_delivery_id_collision_has_one_winner(self):
        barrier = threading.Barrier(2)
        results = []

        def insert(raw, run):
            barrier.wait()
            try:
                results.append(self.enqueue(raw=raw, run=run))
            except app_host.HostError:
                results.append('conflict')

        threads = [threading.Thread(target=insert, args=(b'one', 42)),
                   threading.Thread(target=insert, args=(b'two', 43))]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=5)
            self.assertFalse(thread.is_alive())
        self.assertCountEqual(results, [True, 'conflict'])
        with sqlite3.connect(self.path) as db:
            self.assertEqual(db.execute('SELECT count(*) FROM deliveries').fetchone(), (1,))


if __name__ == '__main__':
    unittest.main()
