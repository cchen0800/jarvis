import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch, MagicMock
import wave
from tools import voice_dataset as data


class DatasetTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.root = self.home/'dataset'

    def clip(self, name, value=1, rate=16000):
        p = self.home/name
        with wave.open(str(p), 'wb') as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(rate)
            w.writeframes(struct.pack('<h', value)*rate)
        return p

    def add(self, name='a.wav', value=1, session='one', split='train', label='target_wake'):
        return data.import_clip(self.root, self.clip(name,value), label, session, 'bed-tv', split)

    def test_duplicate_and_cross_split_session_are_rejected(self):
        self.add()
        with self.assertRaisesRegex(ValueError, 'already'):
            self.add('copy.wav', split='test', session='different')
        with self.assertRaisesRegex(ValueError, 'session'):
            self.add('b.wav', value=2, split='test')
        self.assertEqual(len(data.rows(self.root)), 1)

    def test_uncertain_clips_never_train_and_modified_audio_is_rejected(self):
        self.add(label='uncertain')
        self.assertEqual(data.selected(self.root, 'train'), [])
        row = self.add('b.wav', value=2)
        (self.root/row['file']).write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, 'changed'):
            data.selected(self.root, 'train')

    def test_wrong_recording_format_is_rejected(self):
        with self.assertRaisesRegex(ValueError, '16 kHz'):
            data.import_clip(self.root, self.clip('wrong.wav',rate=8000),
                             'target_wake','one','bed','train')

    def test_training_only_sees_training_clips_and_never_installs(self):
        for n in range(24):
            self.add(f'{n}.wav', value=n+1, label='target_wake' if n<12 else 'tv')
        held = self.add('held.wav', value=30, session='two', split='test')
        def fake_train(**kw):
            Path(kw['output_path']).write_bytes(b'candidate')
        with patch('openwakeword.custom_verifier_model.train_custom_verifier', side_effect=fake_train) as train:
            result = data.train(self.root)
        self.assertFalse(result['installed'])
        model = Path(result['candidate'])
        self.assertTrue(model.is_relative_to(self.root/'candidates'))
        provenance = json.loads(model.with_name('training.json').read_text())
        self.assertNotIn(held['sha256'], provenance['training_clips'])
        self.assertEqual(len(train.call_args.kwargs['positive_reference_clips']), 12)

    def test_evaluation_compares_same_held_out_clips_and_reports_counts(self):
        self.add(session='test-session',split='test')
        self.add('negative.wav',value=2,session='test-session',split='test',label='tv')
        candidate = self.home/'verifier.pkl'
        candidate.write_bytes(b'candidate')
        provenance = {'sha256':data.hashlib.sha256(b'candidate').hexdigest(),
                      'training_clips':[], 'training_sessions':['training-session']}
        candidate.with_name('training.json').write_text(json.dumps(provenance))
        fake = MagicMock()
        fake.predict_clip.side_effect = [[{'hey_jarvis':v}] for v in (.9,.8,.9,.1)]
        with patch('openwakeword.model.Model',return_value=fake):
            report = data.evaluate(self.root,candidate,None)
        self.assertEqual(report['counts']['baseline/bed-tv']['false_activations'],1)
        self.assertEqual(report['counts']['candidate/bed-tv']['false_activations'],0)
        self.assertEqual(report['counts']['candidate/bed-tv']['detected'],1)
        provenance['training_sessions']=['test-session']
        candidate.with_name('training.json').write_text(json.dumps(provenance))
        with self.assertRaisesRegex(ValueError, 'overlap'):
            data.evaluate(self.root,candidate,None)
