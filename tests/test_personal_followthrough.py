"""Personal items must survive the day without repeating or claiming false completion."""
import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

from tests import support
from homectl import config, jobs, messaging, personal, settings


class PersonalFollowthrough(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.now = datetime(2026, 9, 26, 13).timestamp()
        self.fake = messaging.FakeTransport()
        self.starts = []
        for patch in (
            mock.patch.object(personal, 'FILE', root / 'personal.sqlite3'),
            mock.patch.object(jobs, 'FILE', root / 'jobs.jsonl'),
            mock.patch.object(messaging, 'FILE', root / 'outbox.jsonl'),
            mock.patch.object(settings, 'FILE', root / 'settings.json'),
            mock.patch.object(messaging, '_TRANSPORT', self.fake),
            mock.patch.object(personal.time, 'time', side_effect=lambda: self.now),
            mock.patch.object(personal, '_start_worker', side_effect=lambda r: self.starts.append(dict(r))),
            mock.patch('homectl.standby.is_off', return_value=False),
            mock.patch('homectl.ambient.is_quiet', return_value=False),
            mock.patch('homectl.initiative.ceiling', return_value=3),
            mock.patch.dict(config.ENV, {'MESSAGING_POLICY': '1', 'PROACTIVE_ENABLED': '1'}),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def due(self, seconds=60):
        return datetime.fromtimestamp(self.now + seconds).isoformat()

    def add(self, **kw):
        return personal.action('add', title='Renew lease', **kw)['item']

    def get(self, row):
        return personal.action('get', task_id=row['id'])['item']

    def test_undated_commitment_is_remembered_without_nagging(self):
        row = self.add(next_action='Compare renewal options', project='Home')
        self.assertIn('Renew lease', personal.context())
        for _ in range(4):
            personal.tick(self.now)
            self.now += 86400
        self.assertEqual(self.fake.attempts, 0)
        self.assertEqual(self.starts, [])
        self.assertEqual(self.get(row)['state'], 'open')

    def test_follow_up_sends_once_across_days_and_a_fresh_read(self):
        row = self.add(follow_up_at=self.due(), next_action='Read the renewal offer')
        self.assertEqual(personal.tick(self.now), [])
        self.now += 61
        out = personal.tick(self.now)
        self.assertEqual(out[0]['state'], 'sent')
        self.assertIn('Read the renewal offer', out[0]['body'])
        self.now += 86400
        self.assertEqual(personal.tick(self.now), [])
        self.assertTrue(self.get(row)['notified'])
        self.assertEqual(self.fake.attempts, 1)

    def test_done_and_drop_cancel_deferred_notices(self):
        for action in ('complete', 'dismiss'):
            row = self.add(follow_up_at=self.due())
            self.now += 61
            with mock.patch('homectl.ambient.is_quiet', return_value=True):
                msg = personal.tick(self.now)[0]
            personal.action(action, task_id=row['id'])
            messaging.drain()
            self.assertEqual(messaging.lookup(msg['key'])['state'], 'cancelled')
        self.assertEqual(self.fake.attempts, 0)

    def test_snooze_is_one_new_event_not_a_daily_repeat(self):
        row = self.add(follow_up_at=self.due())
        self.now += 61
        personal.tick(self.now)
        personal.action('snooze', task_id=row['id'], minutes=120)
        self.now += 7199
        self.assertEqual(personal.tick(self.now), [])
        self.now += 2
        personal.tick(self.now)
        self.assertEqual(self.fake.attempts, 2)
        self.now += 86400
        self.assertEqual(personal.tick(self.now), [])

    def test_duplicate_capture_and_plain_edit_do_not_rearm(self):
        due = self.due()
        row = self.add(follow_up_at=due)
        again = self.add(follow_up_at=due)
        self.assertEqual(row['id'], again['id'])
        self.now += 61
        personal.tick(self.now)
        personal.action('update', task_id=row['id'], next_action='Read carefully')
        self.assertEqual(personal.tick(self.now), [])
        self.assertEqual(self.fake.attempts, 1)

    def test_preparation_waits_until_scheduled_and_keeps_commitment_open(self):
        row = self.add(work='Draft a renewal question', follow_up_at=self.due())
        personal.tick(self.now)
        self.assertEqual(self.starts, [])
        self.now += 61
        personal.tick(self.now)
        self.assertEqual(len(self.starts), 1)
        personal.tick(self.now)
        self.assertEqual(len(self.starts), 1)
        with mock.patch.object(personal, '_prepare', return_value='Draft: What are the renewal terms?'):
            personal._worker(self.starts[0])
        out = personal.tick(self.now)
        self.assertEqual(out[0]['kind'], 'personal_result')
        self.assertIn('Draft: What are the renewal terms?', out[0]['body'])
        self.assertEqual(self.get(row)['state'], 'open')
        self.assertEqual(self.get(row)['work_state'], 'completed')
        personal.action('snooze', task_id=row['id'], minutes=60)
        saved = self.get(row)['previous_preparations']
        self.assertIn('renewal terms', saved[0]['result'])
        self.now += 3601
        personal.tick(self.now)
        self.assertEqual(len(self.starts), 1)

    def test_cancel_while_work_is_running_discards_its_late_result(self):
        row = self.add(work='Draft a renewal question')
        personal.tick(self.now)
        personal.action('dismiss', task_id=row['id'])
        with mock.patch.object(personal, '_prepare', return_value='Late draft'):
            personal._worker(self.starts[0])
        self.assertEqual(personal.tick(self.now), [])
        self.assertEqual(self.fake.attempts, 0)
        self.assertEqual(jobs.get(self.starts[0]['job_id'])['state'], 'cancelled')

    def test_reschedule_cancels_old_work_and_does_not_deliver_stale_output(self):
        row = self.add(work='Draft a renewal question')
        personal.tick(self.now)
        old = self.starts[0]
        personal.action('prepare', task_id=row['id'], work='Prepare a moving checklist',
                        follow_up_at=self.due(7200))
        with mock.patch.object(personal, '_prepare', return_value='Old result'):
            personal._worker(old)
        self.assertEqual(personal.tick(self.now), [])
        self.assertEqual(self.fake.attempts, 0)
        self.now += 7201
        personal.tick(self.now)
        self.assertEqual(len(self.starts), 2)
        self.assertNotEqual(old['job_id'], self.starts[1]['job_id'])

    def test_abandoned_worker_times_out_without_replaying_the_job(self):
        row = self.add(work='Prepare a checklist')
        personal.tick(self.now)
        self.now += 361
        out = personal.tick(self.now)
        self.assertIn('Could not prepare', out[0]['body'])
        self.assertEqual(self.get(row)['work_state'], 'failed')
        self.now += 86400
        personal.tick(self.now)
        self.assertEqual(len(self.starts), 1)

    def test_orphan_job_link_is_recovered_without_starting_it_again(self):
        row = self.add(work='Prepare a checklist')
        jid = personal._key(row)
        jobs.request('personal', row['work'], job_id=jid, limits={'deadline_s': 360})
        jobs.start(jid)
        personal.tick(self.now)
        self.assertEqual(self.get(row)['job_id'], jid)
        self.assertEqual(self.starts, [])
        self.now += 361
        self.assertIn('Could not prepare', personal.tick(self.now)[0]['body'])

    def test_daily_work_budget_cannot_be_evaded_by_completing_items(self):
        for n in range(3):
            row = self.add(work=f'Prepare option {n}')
            personal.tick(self.now)
            if n < 2:
                personal.action('complete', task_id=row['id'])
        self.assertEqual(len(self.starts), 2)
        self.now += 86400
        personal.tick(self.now)
        self.assertEqual(len(self.starts), 3)

    def test_a_second_preparation_waits_and_quiet_hours_prevent_new_work(self):
        self.add(work='Prepare option A')
        self.add(work='Prepare option B')
        with mock.patch('homectl.ambient.is_quiet', return_value=True):
            personal.tick(self.now)
        self.assertEqual(self.starts, [])
        personal.tick(self.now)
        personal.tick(self.now)
        self.assertEqual(len(self.starts), 1)

    def test_invalid_input_has_no_side_effects(self):
        for kwargs in ({'follow_up_at': '2000-01-01'}, {'priority': 'urgent'},
                       {'work': 'x' * 3001}):
            with self.assertRaises(ValueError):
                self.add(**kwargs)
        self.assertEqual(personal.action()['items'], [])
        self.assertEqual(messaging.outbox(), [])

    def test_personal_work_and_delivery_continue_with_room_off(self):
        from homectl import ambient
        row = self.add(work='Prepare a checklist')
        with mock.patch('homectl.standby.is_off', return_value=True), \
             mock.patch('homectl.initiative.ceiling', return_value=0):
            self.assertTrue(ambient.tick(self.now, force=True)['off'])
            self.assertEqual(len(self.starts), 1)
            with mock.patch.object(personal, '_prepare', return_value='A useful checklist'):
                personal._worker(self.starts[0])
            out = ambient.tick(self.now + 61, force=True)
            self.assertEqual(out['personal'][0]['state'], 'sent')
        self.assertEqual(self.get(row)['state'], 'open')

    def test_personal_pause_stops_work_and_deferred_delivery(self):
        self.add(work='Prepare a checklist')
        settings.update({'personal_enabled': False})
        personal.tick(self.now)
        self.assertEqual(self.starts, [])
        msg = messaging.send('chris', 'Saved result', 'personal:test:0', kind='personal_result')
        self.assertEqual(msg['state'], 'queued')
        self.assertEqual(messaging.drain(), [])
        settings.update({'personal_enabled': True})
        self.assertEqual(messaging.drain()[0]['state'], 'sent')

    def test_personal_quiet_hours_apply_even_without_legacy_policy_flag(self):
        with mock.patch.dict(config.ENV, {'MESSAGING_POLICY': '0'}), \
             mock.patch('homectl.ambient.is_quiet', return_value=True):
            msg = messaging.send('chris', 'Prepared result', 'personal:test:0', kind='personal_result')
        self.assertEqual(msg['state'], 'queued')
        self.assertEqual(self.fake.attempts, 0)

    def test_personal_check_ins_share_the_existing_daily_phone_budget(self):
        messaging.send('chris', 'Other reminder', 'other', kind='proactive')
        for n in range(2):
            personal.action('add', title=f'Personal {n}', follow_up_at=self.due())
        self.now += 61
        out = personal.tick(self.now)
        self.assertEqual([r['state'] for r in out], ['sent', 'queued'])
        self.assertEqual(self.fake.attempts, 2)

    def test_phone_and_voice_share_the_same_record_and_guests_cannot_read_it(self):
        import server
        from homectl import live
        row = server.ROUTES['POST']['/personal']({}, {'action': 'add', 'title': 'Book dentist'})['item']
        self.assertEqual(server.ROUTES['GET']['/personal']({}, {})['items'][0]['id'], row['id'])
        with mock.patch.object(live.Tools, '_server_post', side_effect=lambda path, body, **kw:
                               server.ROUTES['POST'][path]({}, body)):
            result = live.Tools().run('personal_task', {'action': 'complete', 'task_id': row['id']})
        self.assertEqual(result['result']['item']['state'], 'completed')
        for role in server.GUEST_ROLES:
            self.assertNotIn('/personal', server.allowed_paths(role))

    def test_prepare_profile_has_only_read_tools_and_no_inherited_integrations(self):
        import brain
        opts = brain._personal_options()
        self.assertEqual(set(opts.tools), {'Read', 'Glob', 'Grep', 'WebSearch', 'WebFetch'})
        self.assertEqual(opts.allowed_tools, opts.tools)
        self.assertEqual(opts.mcp_servers, {})
        self.assertTrue(opts.strict_mcp_config)
        self.assertEqual(opts.setting_sources, [])
        self.assertEqual(opts.permission_mode, 'dontAsk')
        self.assertLessEqual(opts.max_budget_usd, 0.50)

    def test_the_warm_brain_sees_no_shell_and_no_write_tool(self):
        # allowed_tools only skips the prompt. Under bypassPermissions every
        # built-in the session can see runs unasked, so `tools` is the limit.
        import brain
        for opts in (brain._options(), brain._options(tools=True, turns=3)):
            self.assertEqual(set(opts.tools), {'Read', 'Glob', 'Grep', 'WebSearch', 'WebFetch'})
            for never in ('Bash', 'Write', 'Edit', 'MultiEdit', 'NotebookEdit'):
                self.assertNotIn(never, opts.tools)
        bare = brain._options(tools=False)
        self.assertEqual(bare.tools, [])
        self.assertTrue(bare.strict_mcp_config, "no tools must not inherit mcp__home")


class PreparationSession(unittest.IsolatedAsyncioTestCase):
    async def test_partial_or_budget_limited_output_is_not_reported_as_finished(self):
        import brain
        import claude_agent_sdk as sdk
        from types import SimpleNamespace
        for subtype, is_error, succeeds in (('success', False, True),
                                            ('error_max_budget_usd', True, False)):
            result = sdk.ResultMessage(subtype=subtype, duration_ms=1, duration_api_ms=1,
                                       is_error=is_error, num_turns=1, session_id='test')
            async def messages():
                yield sdk.AssistantMessage(content=[sdk.TextBlock(text='Written artifact')], model='test')
                yield result
            client = SimpleNamespace(connect=mock.AsyncMock(), query=mock.AsyncMock(),
                                     disconnect=mock.AsyncMock(), receive_response=messages)
            with mock.patch.object(sdk, 'ClaudeSDKClient', return_value=client):
                if succeeds:
                    self.assertEqual(await brain.ask_background('Prepare', profile='personal'),
                                     'Written artifact')
                else:
                    with self.assertRaisesRegex(RuntimeError, 'successful result'):
                        await brain.ask_background('Prepare', profile='personal')
            client.disconnect.assert_awaited_once()


if __name__ == '__main__':
    unittest.main()
