"""Regressions from the September voice, stage and initiative audit."""
import asyncio
import io
import json
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

from tests import support
from homectl import answers, audioqueue, config, messaging, settings, watches
from homectl.telegram import TelegramTransport
import server


class AudioStaysRecent(unittest.IsolatedAsyncioTestCase):
    def test_newest_audio_and_boundaries_survive_congestion(self):
        q = audioqueue.AudioQueue(max_seconds=1, bytes_per_second=4)
        opened, closed = object(), object()
        q.put_nowait(opened)
        q.put_nowait(b'old!')
        q.put_nowait(b'new!')
        q.put_nowait(closed)
        self.assertIs(q.get_nowait(), opened)
        self.assertEqual(q.get_nowait(), b'new!')
        self.assertIs(q.get_nowait(), closed)
        self.assertEqual(q.dropped, 1)

    def test_expired_audio_cannot_play_after_a_network_stall(self):
        with mock.patch.object(audioqueue.time, 'monotonic', return_value=10):
            q = audioqueue.AudioQueue()
            q.put_nowait(b'old')
        with mock.patch.object(audioqueue.time, 'monotonic', return_value=12):
            with self.assertRaises(asyncio.QueueEmpty):
                q.get_nowait()

    async def test_waiting_consumer_resumes_and_opening_utterance_survives(self):
        q = audioqueue.AudioQueue(bytes_per_second=4, startup=True)
        pending = asyncio.create_task(q.get())
        await asyncio.sleep(0)
        q.put_nowait(b'whole first sentence')
        self.assertEqual(await pending, b'whole first sentence')
        q.settled()
        q.put_nowait(b'12345678')
        self.assertEqual(q.get_nowait(), b'5678')

    async def test_audio_from_a_capture_thread_wakes_the_sender(self):
        q = audioqueue.AudioQueue()
        pending = asyncio.create_task(q.get())
        await asyncio.sleep(0)
        await asyncio.to_thread(q.put_nowait, b'fresh')
        self.assertEqual(await asyncio.wait_for(pending, 0.5), b'fresh')


class IsolatedStores(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        for module, name in ((messaging, 'outbox.jsonl'), (watches, 'watches.sqlite3'),
                             (answers, 'answers.sqlite3'), (settings, 'settings.json')):
            patch = mock.patch.object(module, 'FILE', root / name)
            patch.start()
            self.addCleanup(patch.stop)
        self.fake = messaging.FakeTransport()
        patch = mock.patch.object(messaging, '_TRANSPORT', self.fake)
        patch.start()
        self.addCleanup(patch.stop)
        patch = mock.patch.dict(config.ENV, {'MESSAGING_POLICY': '1', 'PROACTIVE_ENABLED': '1'})
        patch.start()
        self.addCleanup(patch.stop)
        for target, val in [('homectl.standby.is_off', False), ('homectl.initiative.ceiling', 3),
                            ('homectl.ambient.is_quiet', False)]:
            patch = mock.patch(target, return_value=val)
            patch.start()
            self.addCleanup(patch.stop)


class QuietPersistentDelivery(IsolatedStores):
    def test_quiet_message_waits_then_sends_exactly_once(self):
        with mock.patch('homectl.ambient.is_quiet', return_value=True):
            self.assertEqual(messaging.send('chris', 'Reminder', 'a', kind='proactive')['state'], 'queued')
            self.assertEqual(messaging.drain(), [])
        self.assertEqual(messaging.drain()[0]['state'], 'sent')
        messaging.drain()
        messaging.send('chris', 'Reminder', 'a', kind='proactive')
        self.assertEqual(self.fake.attempts, 1)

    def test_pause_budget_and_expiry_apply_to_queued_work(self):
        settings.update({'proactive': False})
        self.assertEqual(messaging.send('chris', 'a', 'a', kind='proactive')['state'], 'queued')
        self.assertEqual(messaging.drain(), [])
        settings.update({'proactive': True})
        messaging.drain()
        messaging.send('chris', 'b', 'b', kind='proactive')
        self.assertEqual(messaging.send('chris', 'c', 'c', kind='proactive', expires_at=time.time()-1)['state'], 'queued')
        messaging.drain()
        self.assertEqual(messaging.lookup('c')['state'], 'cancelled')
        self.assertEqual(self.fake.attempts, 2)

    def test_paused_notices_cannot_starve_a_requested_result(self):
        with mock.patch('homectl.ambient.is_quiet', return_value=True):
            for n in range(6):
                messaging.send('chris', 'notice', str(n), kind='proactive')
            messaging.send('chris', 'result', 'requested', kind='requested_result')
        settings.update({'proactive': False})
        self.assertEqual(messaging.drain()[0]['key'], 'requested')
        self.assertEqual(self.fake.attempts, 1)

    def test_lost_response_is_never_automatically_replayed(self):
        self.fake.mode = 'uncertain'
        self.assertEqual(messaging.send('chris', 'x', 'x')['state'], 'uncertain')
        messaging.drain()
        messaging.send('chris', 'x', 'x')
        self.assertEqual(self.fake.attempts, 1)


class PersistentWatches(IsolatedStores):
    def test_due_watch_survives_reload_and_dismiss_cancels_queued_notice(self):
        due = datetime.fromtimestamp(time.time()+60).isoformat()
        row = watches.action('add', text='Review the report', due_at=due)['watch']
        now = row['due'] + 1
        with mock.patch('homectl.ambient.is_quiet', return_value=True):
            out = watches.tick(now)
        self.assertEqual(out[0]['state'], 'queued')
        self.assertEqual(watches.rows()[0]['state'], 'notified')
        watches.action('dismiss', watch_id=row['id'])
        messaging.drain()
        self.assertEqual(self.fake.attempts, 0)
        self.assertEqual(messaging.lookup(out[0]['key'])['state'], 'cancelled')

    def test_exact_page_condition_and_snooze_create_one_new_generation(self):
        row = watches.action('add', text='Tickets available', url='https://example.com', contains='buy tickets')['watch']
        now = time.time()
        with mock.patch.object(watches, '_page', return_value='not yet'):
            self.assertEqual(watches.tick(now), [])
        with mock.patch.object(watches, '_page', return_value='now buy tickets here'):
            out = watches.tick(now+301)
            self.assertEqual(len(out), 1)
            self.assertEqual(watches.tick(now+602), [])
        snoozed = watches.action('snooze', watch_id=row['id'], minutes=15)['watch']
        self.assertEqual(snoozed['generation'], 1)
        self.assertEqual(snoozed['url'], row['url'])
        self.assertEqual(snoozed['contains'], row['contains'])
        self.assertIsNone(snoozed['due'])
        with mock.patch.object(watches, '_page', return_value='not yet') as page:
            self.assertEqual(watches.tick(snoozed['snoozed_until']-1), [])
            page.assert_not_called()
            self.assertEqual(watches.tick(snoozed['snoozed_until']+1), [])
        with mock.patch.object(watches, '_page', return_value='buy tickets'):
            self.assertEqual(len(watches.tick(snoozed['snoozed_until']+302)), 1)

    def test_completed_reminder_cancels_queued_followthrough(self):
        row = watches.action('add', text='Send the report',
            due_at=datetime.fromtimestamp(time.time()+60).isoformat())['watch']
        with mock.patch('homectl.ambient.is_quiet', return_value=True):
            notice = watches.tick(row['due']+1)[0]
        completed = watches.action('complete', watch_id=row['id'])['watch']
        self.assertEqual(completed['state'], 'completed')
        self.assertEqual(messaging.lookup(notice['key'])['state'], 'cancelled')
        self.assertEqual(watches.tick(row['due']+400), [])

    def test_invalid_watch_cannot_silently_become_active(self):
        for kw in ({}, {'url': 'http://example.com', 'contains': 'yes'},
                   {'due_at': '2000-01-01'}, {'url': 'https://example.com'}):
            with self.assertRaises(ValueError):
                watches.action('add', text='watch', **kw)
        self.assertEqual(watches.rows(), [])


class MorningPlans(IsolatedStores):
    def setUp(self):
        super().setUp()
        self.now = datetime(2026, 9, 26, 9, 0).timestamp()
        self.facts = {'day': '2026-09-26', 'plan': {'found': False}}
        patch = mock.patch('homectl.health.today', side_effect=lambda day: self.facts)
        self.health = patch.start()
        self.addCleanup(patch.stop)
        patch = mock.patch.object(messaging, 'now', side_effect=lambda: self.now)
        patch.start()
        self.addCleanup(patch.stop)

    def test_home_list_does_not_become_a_recurring_phone_reminder(self):
        with mock.patch('homectl.today.facts', return_value={
                'tasks': ['sifted flour'], 'health': {}}), \
             mock.patch('homectl.dashboard.tasks', return_value=[{
                 'id': '80e15dcc', 'text': 'sifted flour', 'done': False}]):
            for offset in range(4):
                self.assertEqual(watches.tick(self.now + offset * 86400), [])
        self.assertEqual(self.fake.attempts, 0)
        self.assertEqual(messaging.outbox(), [])

    def test_dated_plan_sends_once_even_after_another_tick(self):
        self.facts['plan'] = {'found': True, 'what': 'Day B'}
        out = watches.tick(self.now)
        self.assertEqual(out[0]['body'], "Today's recorded training plan: Day B")
        self.assertEqual(watches.tick(self.now + 60), [])
        self.assertEqual(self.fake.attempts, 1)
        self.health.assert_called_once_with('2026-09-26')

    def test_yesterdays_snapshot_is_not_a_plan_for_today(self):
        self.facts.update(day='2026-09-25', plan={'found': True, 'what': 'Day B'})
        self.assertEqual(watches.tick(self.now), [])
        self.assertEqual(self.fake.attempts, 0)

    def test_completed_training_does_not_get_a_nudge(self):
        self.facts.update(plan={'found': True, 'what': 'Day B'},
                          workout={'today': True, 'finished': True})
        self.assertEqual(watches.tick(self.now), [])
        self.assertEqual(self.fake.attempts, 0)

    def test_legacy_message_for_today_still_prevents_a_second_send(self):
        messaging.send('chris', 'For today: sifted flour', 'plan:2026-09-26', kind='proactive')
        self.facts['plan'] = {'found': True, 'what': 'Day B'}
        self.assertEqual(watches.tick(self.now), [])
        self.assertEqual(self.fake.attempts, 1)
        self.health.assert_not_called()

    def test_quiet_hours_and_morning_window_still_apply(self):
        self.facts['plan'] = {'found': True, 'what': 'Day B'}
        for hour in (8, 12):
            self.assertEqual(watches.tick(datetime(2026, 9, 26, hour).timestamp()), [])
        with mock.patch('homectl.ambient.is_quiet', return_value=True):
            self.assertEqual(watches.tick(self.now), [])
        self.health.assert_not_called()
        self.assertEqual(self.fake.attempts, 0)

    def test_an_explicit_reminder_still_sends_without_a_daily_plan(self):
        with mock.patch.object(watches.time, 'time', return_value=self.now - 120):
            watches.action('add', text='Buy flour',
                           due_at=datetime.fromtimestamp(self.now - 60).isoformat())
        out = watches.tick(self.now)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]['body'], 'Buy flour')
        self.assertEqual(watches.tick(self.now + 86400), [])
        self.assertEqual(self.fake.attempts, 1)


class StageHonesty(IsolatedStores):
    def test_same_version_old_ack_is_not_a_render_confirmation(self):
        with mock.patch.object(server.stage, 'state', return_value={'version': 2, 'at': 0}), \
             mock.patch.object(server.stage, 'last_ack', return_value={'version': 2, 'ok': True, 't': time.time()-600}):
            self.assertFalse(server._page_drawn({})['drawn'])

    def test_fresh_ack_for_another_answer_is_not_confirmation(self):
        with mock.patch.object(server.stage, 'state', return_value={'version': 2, 'payload': {'answer_id': 'new'}}), \
             mock.patch.object(server.stage, 'last_ack', return_value={'version': 2, 'ok': True, 't': time.time(), 'answer_id': 'old'}):
            self.assertFalse(server._page_drawn({})['drawn'])

    def test_history_is_bounded_and_long_written_answers_keep_sources(self):
        for n in range(25):
            row = answers.save({'title': str(n), 'summary': 'Details', 'layout': 'comparison',
                                'items': [{'label':'Option A', 'detail':'Why', 'value': float('nan')}],
                                'sources': [{'url':'javascript:alert(1)'}, {'url':'https://example.com', 'label':'Evidence'}]})
        history = answers.history()
        self.assertEqual(len(history), 20)
        self.assertEqual(history[0]['answer_id'], row['answer_id'])
        self.assertNotIn('value', row['items'][0])
        self.assertEqual(len(row['sources']), 1)
        self.assertIn('https://example.com', answers.written(row))


class TelegramReceipts(unittest.TestCase):
    def setUp(self):
        p = mock.patch.dict(config.ENV, {'MESSAGING_TG_TOKEN': 'test-token', 'MESSAGING_TG_CHAT': '123'})
        p.start()
        self.addCleanup(p.stop)

    def test_dev_refuses_real_requests(self):
        with mock.patch('urllib.request.urlopen') as url:
            with self.assertRaises(messaging.RealTransportRefused):
                TelegramTransport().send({'to':'chris', 'body':'test'})
            url.assert_not_called()

    def test_receipt_required_and_long_results_use_one_document(self):
        with mock.patch('homectl.devmode.faking', return_value=False), \
             mock.patch('urllib.request.urlopen', return_value=io.BytesIO(b'{"ok":true,"result":{"message_id":42}}')) as url:
            self.assertEqual(TelegramTransport().send({'to':'chris','body':'x'*5000}), 'telegram:42')
            self.assertTrue(url.call_args.args[0].full_url.endswith('/sendDocument'))
            self.assertIn(b'x'*5000, url.call_args.args[0].data)
        with mock.patch('homectl.devmode.faking', return_value=False), \
             mock.patch('urllib.request.urlopen', side_effect=TimeoutError('credential URL')):
            with self.assertRaisesRegex(messaging.Uncertain, '^Telegram response lost; delivery unknown$'):
                TelegramTransport().send({'to':'chris','body':'x'})

    def test_other_recipient_is_refused(self):
        with mock.patch('homectl.devmode.faking', return_value=False), mock.patch('urllib.request.urlopen') as url:
            with self.assertRaises(messaging.TransportError):
                TelegramTransport().send({'to':'someone else','body':'x'})
            url.assert_not_called()


class LocalCommandFallback(unittest.IsolatedAsyncioTestCase):
    async def test_unknown_command_hands_original_audio_to_live(self):
        import numpy as np
        import ears
        sess = ears.Session(None)
        sess.local_first = True
        sess.utter = [np.arange(32000, dtype=np.int16)]
        pcm = sess.utter[0].copy()
        sess.utter_s, sess.silence_s = 2, 0.8
        sess.send = mock.AsyncMock()
        sess.run_live = mock.AsyncMock()
        with mock.patch.object(ears.BRAIN, 'ready', return_value=True), \
             mock.patch.object(ears.BRAIN, 'transcribe', new=mock.AsyncMock(return_value='Jarvis explain the moon')), \
             mock.patch.object(ears, 'live_enabled', return_value=True), \
             mock.patch.object(ears, '_post', return_value={'matched':False}) as post, \
             mock.patch.object(sess, '_heard_voice'):
            await sess.finish_utterance()
            await asyncio.sleep(0)
        self.assertEqual(post.call_args.args[0], '/ask/fast')
        self.assertTrue(np.array_equal(pcm, sess.handoff))
        self.assertTrue(sess.handoff_is_request)
        sess.run_live.assert_awaited_once()

    def test_fast_miss_never_calls_a_conversation_model(self):
        with mock.patch.object(server, '_fast_intent', return_value=None), \
             mock.patch.object(server, '_ask_route') as model:
            self.assertFalse(server.ask_fast('explain the moon', speak=False)['matched'])
            model.assert_not_called()
