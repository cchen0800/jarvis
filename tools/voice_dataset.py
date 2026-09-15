#!/usr/bin/env python3
"""Label room recordings, train a candidate, and evaluate on held-out clips.

No microphone is opened and no production model is changed. Imports require
an explicit label, recording session and acoustic condition.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import uuid
import wave

ROOT = Path(__file__).resolve().parent.parent / 'var/voice_training'
LABELS = ('target_wake', 'tv', 'other', 'noise', 'uncertain')
SPLITS = ('train', 'validation', 'test')


def rows(root):
    path = root / 'manifest.json'
    return json.loads(path.read_text()) if path.exists() else []


def import_clip(root, source, label, session, condition, split):
    if label not in LABELS or split not in SPLITS or not session.strip() or not condition.strip():
        raise ValueError('an explicit label, session, condition and split are required')
    data = source.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    with wave.open(str(source), 'rb') as w:
        if (w.getframerate(), w.getnchannels(), w.getsampwidth(), w.getcomptype()) != (16000, 1, 2, 'NONE'):
            raise ValueError('use uncompressed mono 16 kHz, 16-bit PCM WAV')
        seconds = w.getnframes() / 16000
        if not 0.5 <= seconds <= 120:
            raise ValueError('clips must be between 0.5 and 120 seconds')
    current = rows(root)
    if any(r['sha256'] == digest for r in current):
        raise ValueError('this exact recording is already in the dataset')
    if any(r['session'] == session and r['split'] != split for r in current):
        raise ValueError('one recording session cannot cross training/evaluation splits')
    root.mkdir(parents=True, exist_ok=True)
    clips = root / 'clips'
    clips.mkdir(exist_ok=True)
    dest = clips / (digest + '.wav')
    dest.write_bytes(data)
    dest.chmod(0o600)
    row = dict(sha256=digest, file=str(dest.relative_to(root)), label=label,
               session=session, condition=condition, split=split, seconds=seconds)
    current.append(row)
    tmp = root / 'manifest.tmp'
    tmp.write_text(json.dumps(current, indent=2)+'\n')
    tmp.chmod(0o600)
    tmp.replace(root / 'manifest.json')
    return row


def selected(root, split):
    chosen = [r for r in rows(root) if r['split'] == split and r['label'] != 'uncertain']
    for r in chosen:
        if hashlib.sha256((root/r['file']).read_bytes()).hexdigest() != r['sha256']:
            raise ValueError('a recording changed after labeling')
    return chosen


def summary(root):
    result = {}
    for r in rows(root):
        key = r['split'] + '/' + r['label'] + '/' + r['condition']
        result[key] = result.get(key, 0) + 1
    return result


def train(root):
    chosen = selected(root, 'train')
    positive = [str(root/r['file']) for r in chosen if r['label'] == 'target_wake']
    negative = [str(root/r['file']) for r in chosen if r['label'] != 'target_wake']
    if min(len(positive), len(negative)) < 12:
        raise ValueError('need at least 12 labelled training clips in each class')
    from openwakeword.custom_verifier_model import train_custom_verifier
    folder = root / 'candidates' / uuid.uuid4().hex[:12]
    folder.mkdir(parents=True)
    model = folder / 'verifier.pkl'
    train_custom_verifier(positive_reference_clips=positive,
        negative_reference_clips=negative, output_path=str(model),
        model_name='hey_jarvis', inference_framework='onnx')
    (folder/'training.json').write_text(json.dumps({
        'sha256': hashlib.sha256(model.read_bytes()).hexdigest(),
        'training_clips': [r['sha256'] for r in chosen],
        'training_sessions': sorted({r['session'] for r in chosen})}, indent=2))
    return {'candidate': str(model), 'installed': False}


def evaluate(root, candidate, baseline, split='test', threshold=0.5, verifier_threshold=0.5):
    if not all(0 <= t <= 1 for t in (threshold, verifier_threshold)):
        raise ValueError('thresholds must be finite values between zero and one')
    if split not in ('validation', 'test'):
        raise ValueError('evaluation uses validation or test recordings only')
    chosen = selected(root, split)
    if not any(r['label']=='target_wake' for r in chosen) or not any(r['label']!='target_wake' for r in chosen):
        raise ValueError('evaluation needs both target wakes and negative recordings')
    provenance = json.loads(candidate.with_name('training.json').read_text())
    if hashlib.sha256(candidate.read_bytes()).hexdigest() != provenance['sha256']:
        raise ValueError('candidate checksum does not match its training record')
    if any(r['sha256'] in provenance['training_clips'] or r['session'] in provenance['training_sessions'] for r in chosen):
        raise ValueError('evaluation recordings overlap the training data')
    from openwakeword.model import Model
    scores = []
    for name, model_path in (('baseline', baseline), ('candidate', candidate)):
        extra = ({'custom_verifier_models': {'hey_jarvis': str(model_path)},
                  'custom_verifier_threshold': verifier_threshold} if model_path else {})
        model = Model(wakeword_models=['hey_jarvis'], inference_framework='onnx', **extra)
        for r in chosen:
            model.reset()
            predictions = model.predict_clip(str(root/r['file']))
            peak = max((float(p.get('hey_jarvis', 0)) for p in predictions), default=0)
            scores.append(dict(model=name, clip=r['sha256'], label=r['label'],
                               condition=r['condition'], peak=peak, fired=peak>=threshold))
    counts = {}
    for r in scores:
        c = counts.setdefault(r['model']+'/'+r['condition'],
                              dict(targets=0, detected=0, negatives=0, false_activations=0))
        if r['label'] == 'target_wake':
            c['targets'] += 1
            c['detected'] += int(r['fired'])
        else:
            c['negatives'] += 1
            c['false_activations'] += int(r['fired'])
    return {'split':split, 'wake_threshold':threshold, 'verifier_threshold':verifier_threshold,
            'metric':'clip detection only; not end-to-end command accuracy or false wakes per hour',
            'counts':counts, 'scores':scores, 'installed':False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=ROOT)
    sub = parser.add_subparsers(dest='action', required=True)
    imp = sub.add_parser('import')
    imp.add_argument('wav', type=Path)
    for name, choices in (('label', LABELS), ('split', SPLITS)):
        imp.add_argument('--'+name, choices=choices, required=True)
    imp.add_argument('--session', required=True)
    imp.add_argument('--condition', required=True)
    sub.add_parser('report')
    sub.add_parser('train')
    ev = sub.add_parser('evaluate')
    ev.add_argument('candidate', type=Path)
    ev.add_argument('--baseline', type=Path)
    ev.add_argument('--split', choices=('validation','test'), default='test')
    ev.add_argument('--threshold', type=float, default=0.5)
    ev.add_argument('--verifier-threshold', type=float, default=0.5)
    args = parser.parse_args()
    try:
        if args.action == 'import':
            result = import_clip(args.root, args.wav, args.label, args.session, args.condition, args.split)
        elif args.action == 'train':
            result = train(args.root)
        elif args.action == 'evaluate':
            result = evaluate(args.root, args.candidate, args.baseline, args.split, args.threshold, args.verifier_threshold)
        else:
            result = summary(args.root)
        print(json.dumps(result, indent=2))
    except (ValueError, OSError, wave.Error) as exc:
        parser.exit(1, str(exc)+'\n')


if __name__ == '__main__':
    main()
