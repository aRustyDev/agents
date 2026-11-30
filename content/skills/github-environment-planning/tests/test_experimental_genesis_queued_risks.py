"""Scheduling counterexamples, not a model of Lambda's real event queue.

The tests deliberately control when an invocation begins and when its write is
released. They do not prove that AWS will deliver, discard, drain or retry an
asynchronous event, or that any real administrator or caller is excluded.
"""
import os
import threading
import unittest
from unittest.mock import patch

import test_experimental_fixture_genesis_initializer as fixture


class BlockedWriteClient(fixture.GenesisClient):
    def __init__(self):
        super().__init__()
        self.entered = threading.Event()
        self.resume = threading.Event()

    def transact_write_items(self, **kwargs):
        self.entered.set()
        if not self.resume.wait(timeout=5):
            raise TimeoutError('test failed to release blocked write')
        return super().transact_write_items(**kwargs)


class QueuedRiskTests(unittest.TestCase):
    def setUp(self):
        self.env = {'FIXTURE_TABLE_ARN': fixture.fixture.ARN,
                    'FIXTURE_TABLE_ID': fixture.fixture.TABLE_ID,
                    'AWS_REGION': 'us-east-1',
                    'FIXTURE_INITIALIZATION_ENABLED': 'true'}

    def test_flag_change_cannot_revoke_an_already_running_write(self):
        # The handler has already passed the flag check and reached the write.
        # Flipping this process's environment flag is a scheduling model; it
        # does not simulate Lambda configuration propagation or execution state.
        client = BlockedWriteClient()
        outcome = []

        def invoke():
            try:
                outcome.append(fixture.initializer.handler({}, fixture.sync_context()))
            except Exception as exc:
                outcome.append(exc)

        with patch.dict(os.environ, self.env, clear=True), patch.object(
                fixture.initializer.dynamo, 'make_client', return_value=client):
            worker = threading.Thread(target=invoke)
            worker.start()
            try:
                self.assertTrue(client.entered.wait(timeout=5))
                os.environ['FIXTURE_INITIALIZATION_ENABLED'] = 'false'
            finally:
                client.resume.set()
                worker.join(timeout=5)
            self.assertFalse(worker.is_alive())
            self.assertEqual(outcome, [{'result': 'synthetic-genesis-observed'}])
            self.assertEqual(len(client.requests), 1)
            with self.assertRaises(RuntimeError):
                fixture.initializer.handler({}, fixture.sync_context())
            self.assertEqual(len(client.requests), 1)

    def test_old_sync_request_can_run_when_reenabled_in_scheduling_model(self):
        # The sync marker is public and carries no epoch or caller identity.
        # This schedules a delayed sync request; it does not model an AWS queue.
        client = fixture.GenesisClient()
        old_payload = {}
        with patch.dict(os.environ, self.env, clear=True), patch.object(
                fixture.initializer.dynamo, 'make_client', return_value=client):
            os.environ['FIXTURE_INITIALIZATION_ENABLED'] = 'false'
            with self.assertRaises(RuntimeError):
                fixture.initializer.handler(old_payload, fixture.sync_context())
            self.assertEqual(client.requests, [])
            os.environ['FIXTURE_INITIALIZATION_ENABLED'] = 'true'
            self.assertEqual(fixture.initializer.handler(old_payload, fixture.sync_context()),
                             {'result': 'synthetic-genesis-observed'})
            with self.assertRaises(RuntimeError):
                fixture.initializer.handler({}, fixture.sync_context())
            self.assertEqual(len(client.requests), 2)


if __name__ == '__main__':
    unittest.main()
