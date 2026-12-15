# Copyright (c) 2026 UTZSTG
# SPDX-License-Identifier: GPL-3.0-only
"""PlanRelay 2: local planning, checkpoints and receipt reconciliation. No job execution."""
import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
import uuid

STATE = '.plan-relay.json'
VIEWS = ('task_plan.md', 'progress.md', 'findings.md')
PROBE_ERRORS = {'not_input_desktop', 'desktop_unverified', 'unsupported_platform',
                'no_foreground', 'input_unavailable', 'ambiguous_time', 'probe_error',
                'slot_unavailable', 'lease_unavailable', 'unspecified'}
IDENTITY = ('binding', 'run_id', 'step', 'target', 'input_version', 'attempt_id')
RECEIPT = set(IDENTITY) | {'event_id', 'observed_at', 'window', 'effect', 'job_id', 'evidence', 'next_check'}


class Refusal(Exception):
    pass


def require(condition, status):
    if not condition:
        raise Refusal(status)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def state_hash(state):
    return digest(json.dumps(state, sort_keys=True, separators=(',', ':')).encode())


def text(value):
    require(isinstance(value, str) and value.strip() and len(value) <= 2000
            and value.isprintable(), 'invalid_text')
    return value.strip()


def exists(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    require(not stat.S_ISLNK(info.st_mode) and not getattr(info, 'st_file_attributes', 0)
            & stat.FILE_ATTRIBUTE_REPARSE_POINT, 'unsafe_path')
    return True


def select(args):
    root = Path(args.root or os.getenv('PWF_PLAN_ROOT') or Path.cwd())
    require(root.is_absolute() and exists(root) and root.is_dir(), 'invalid_selector')
    root = root.resolve(strict=True)
    group = root / '.planning'
    named = exists(group)
    require(not named or group.is_dir(), 'invalid_selector')
    require(args.plan != '' and args.root != '', 'invalid_selector')
    pin = args.plan or os.getenv('PLAN_ID')
    if pin:
        require(isinstance(pin, str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,79}', pin), 'invalid_selector')
        dest = group / pin
        if not exists(dest):
            require(args.action == 'init', 'invalid_selector')
            if not named:
                group.mkdir()
            dest.mkdir()
        require(dest.is_dir(), 'invalid_selector')
        return dest.resolve(), pin
    if named:
        candidates = [p for p in group.iterdir() if exists(p) and p.is_dir()
                      and (exists(p / VIEWS[0]) or exists(p / STATE))]
        require(len(candidates) <= 1, 'ambiguous')
        pointer = group / '.active_plan'
        if exists(pointer):
            require(pointer.is_file() and candidates and
                    pointer.read_text('utf-8-sig').strip() == candidates[0].name, 'unresolved')
        if candidates:
            require(args.action != 'init', 'ambiguous')
            require(not exists(root / VIEWS[0]) or pointer.is_file(), 'ambiguous')
            dest = candidates[0]
            require(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,79}', dest.name), 'invalid_selector')
            return dest, dest.name
    return root, None


def legacy(folder, pin, data):
    mode = 'legacy'
    marker = folder / '.mode'
    if exists(marker):
        flags = set(marker.read_text('utf-8-sig').split())
        require(flags <= {'autonomous', 'gate', 'inject-smart', 'plan-guard-off'}, 'unsupported_mode')
        if 'gate' in flags:
            mode = 'gated'
        elif 'autonomous' in flags:
            mode = 'autonomous'
    stamp = folder / ('.attestation' if pin else '.plan-attestation')
    attested = exists(stamp)
    if attested:
        require(stamp.read_text('utf-8-sig').strip().lower() == digest(data), 'attestation_mismatch')
    else:
        require(mode == 'legacy', 'attestation_missing')
    body = data.decode('utf-8-sig')
    phases = re.split(r'(?im)^###\s+Phase\s+\d+\b', body)[1:]
    require(phases, 'invalid_format')
    statuses = []
    for phase in phases:
        match = re.findall(r'(?im)^[ \t]*-?\s*\*\*Status:\*\*\s*(pending|in_progress|complete)\s*$', phase)
        require(len(match) == 1, 'invalid_format')
        statuses.append(match[0].lower())
    require(statuses.count('in_progress') <= 1, 'invalid_format')
    steps = re.findall(r'(?im)^## Next Step[ \t]*\r?\n([^\r\n]+)', body)
    return dict(mode=mode, attested=attested, writable=False, phases=statuses,
                next_step=steps[0] if len(steps) == 1 else None)


def render(s):
    index = s['index']
    plan = ['# PlanRelay', '', '## Goal', s['goal'], '', '## Next Step', s['next'], '']
    for i, title in enumerate(s['phases']):
        status = 'complete' if i < index else 'in_progress' if i == index else 'pending'
        plan.extend([f'### Phase {i+1}: {title}', f'- **Status:** {status}'])
        if i < index:
            plan.append('- Evidence: ' + s['accepted'][i])
        plan.append('')
    progress = ['# Progress', '', '## Run ' + s['run_id'], ''] + s['log']
    findings = ['# Findings', ''] + s['findings']
    return {name: ('\n'.join(lines) + '\n').encode() for name, lines in
            zip(VIEWS, (plan, progress, findings))}


def atomic(path, data):
    handle, name = tempfile.mkstemp(dir=path.parent, prefix='.relay-')
    try:
        with os.fdopen(handle, 'wb') as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def snapshot(folder):
    result = {}
    for name in (*VIEWS, STATE, '.mode', '.attestation', '.plan-attestation'):
        path = folder / name
        if exists(path):
            require(path.is_file(), 'unsafe_path')
            result[name] = path.read_bytes()
    return result


def hashes(blobs):
    return {name: digest(data) for name, data in blobs.items() if name in VIEWS}


def check_views(s, blobs, repair=False):
    expected, actual = hashes(render(s)), hashes(blobs)
    for name in VIEWS:
        if actual.get(name) != expected[name]:
            require(actual.get(name) == s['previous'].get(name), 'file_conflict')
            require(repair, 'repair_needed')


def summary(s):
    return dict(mode='relay', writable=True, attested=False, run_id=s['run_id'],
                revision=s['revision'], state=s['state'], goal=s['goal'], next_step=s['next'],
                step=None if s['state'] == 'completed' else str(s['index'] + 1),
                total=len(s['phases']), pending=s['pending'], last=s['log'][-1],
                desktop=s.get('desktop'), engine='2.4.0', handoff=s.get('handoff'),
                phase=s['phases'][s['index']] if s['state'] != 'completed' else None)


def closeout(a, folder, s, blobs):
    # Separate evidence only: the terminal state, revision and views stay immutable.
    require(s['state'] in ('completed', 'stopped'), 'not_terminal')
    require(re.fullmatch('[0-9a-f]{32}', s['run_id']), 'invalid_state')
    path = folder / ('closeout-' + s['run_id'] + '.json')
    identity = dict(binding=s['binding'], run_id=s['run_id'], revision=s['revision'],
                    state=s['state'], phases=len(s['phases']), accepted=s['index'],
                    closed_at=s['log'][-1].split()[1], state_sha256=digest(blobs[STATE]))
    goals = ('released', 'retained', 'none', 'unknown')
    schedules = ('deleted', 'none', 'cleanup_pending', 'unknown')
    original = None
    events = []
    if exists(path):
        require(path.is_file(), 'invalid_closeout')
        original = path.read_bytes()
        try:
            record = json.loads(original)
        except ValueError:
            raise Refusal('invalid_closeout')
        require(isinstance(record, dict) and record.get('plan') == identity, 'invalid_closeout')
        require(record.pop('checksum', None) == state_hash(record), 'invalid_closeout')
        events = record.get('events')
        require(isinstance(events, list) and events and record == dict(plan=identity, events=events),
                'invalid_closeout')
        for row in events:
            require(isinstance(row, dict) and set(row) == {'at', 'goal_status', 'schedule_status', 'evidence'}
                    and row['goal_status'] in goals and row['schedule_status'] in schedules
                    and isinstance(row['at'], str) and isinstance(row['evidence'], str), 'invalid_closeout')
    if a.action == 'closeout':
        require(a.after == len(events), 'closeout_conflict')
        require(a.goal_status in goals and a.schedule_status in schedules, 'invalid_closeout')
        events.append(dict(at=datetime.now(timezone.utc).isoformat(), goal_status=a.goal_status,
                           schedule_status=a.schedule_status, evidence=text(a.evidence)))
        require(snapshot(folder) == blobs and (path.read_bytes() if exists(path) else None) == original,
                'file_conflict')
        record = dict(plan=identity, events=events)
        record['checksum'] = state_hash(record)
        data = json.dumps(record, ensure_ascii=False, indent=2).encode()
        atomic(path, data)
        require(path.read_bytes() == data, 'file_conflict')
    return dict(count=len(events), last=events[-1] if events else None)


def start(a):
    require(a.phase and a.goal, 'missing_goal_or_phases')
    phases = [text(p) for p in a.phase]
    return dict(version=2, run_id=uuid.uuid4().hex, goal=text(a.goal), phases=phases,
                index=0, next=phases[0], state='active', pending=None, accepted=[],
                revision=0, done_inputs=[], events=[], attempts=[], log=[], findings=[])


def receipt(s, binding, raw):
    r = json.loads(raw)
    require(isinstance(r, dict) and set(r) == RECEIPT, 'invalid_receipt')
    key = text(r['event_id'])
    require(key not in s['events'], 'duplicate_event')
    p = s['pending']
    require(p and all(p[k] == r[k] for k in IDENTITY) and r['binding'] == binding, 'wrong_attempt')
    for field in ('window', 'job_id', 'next_check', 'evidence'):
        if r[field] is not None:
            text(r[field])
    require(not p['job_id'] or p['job_id'] == r['job_id'], 'wrong_job')
    when = datetime.fromisoformat(text(r['observed_at']).replace('Z', '+00:00'))
    require(when.utcoffset() is not None and when >= datetime.fromisoformat(p['since']), 'stale_event')
    require(r['effect'] in ('observed', 'uncertain', 'blocked', 'manual', 'running'), 'invalid_effect')
    require(r['effect'] != 'running' or (r['job_id'] and r['evidence']), 'missing_evidence')
    require(key == r['event_id'], 'invalid_receipt')
    if r['effect'] == 'manual':
        p['manual'] = True  # sticky even if another observation arrives
    s['events'].append(key)
    p.update(job_id=r['job_id'], since=when.isoformat(), last_receipt=r)
    return json.dumps(r, ensure_ascii=False, separators=(',', ':'))


def update(s, binding, a, now):
    op = a.action
    require(s['state'] not in ('completed', 'stopped'), 'closed')
    require(s['state'] == 'active' or op in ('resume', 'stop'), 'paused')
    if op in ('pause', 'stop', 'resume'):
        require(op != 'resume' or s['state'] == 'paused', 'not_paused')
        s['state'] = {'pause': 'paused', 'stop': 'stopped', 'resume': 'active'}[op]
        return s['state']
    if op in ('note', 'finding'):
        note = text(a.note)
        if op == 'finding':
            s['findings'].append(f'- {now} {note}')
        if a.next_step:
            s['next'] = text(a.next_step)
        return note
    if op == 'desktop':
        require(a.mode in ('auto', 'background', 'exclusive', 'locked'), 'invalid_mode')
        require(a.reason in ('ready', 'busy', 'unknown', 'conflict', 'user', 'away'), 'invalid_reason')
        prior = s.get('desktop') or {}
        if a.coordinated:
            if a.reason == 'conflict':
                require(a.mode == 'locked' and not a.handback, 'lock_required')
            if prior.get('mode') == 'locked' or prior.get('conflicts', 0):
                if a.mode != 'locked' or a.reason == 'ready' or a.handback:
                    require(a.handback, 'handback_required')
                    deadline = prior.get('cooldown_until')
                    require(not deadline or datetime.fromisoformat(now) >= datetime.fromisoformat(deadline),
                            'desktop_cooling')
        failures = prior.get('probe_failures', 0)
        reliable = prior.get('last_reliable')
        error = prior.get('probe_error')
        if a.reason == 'unknown':
            error = a.probe_error if a.probe_error is not None else 'unspecified'
            require(error in PROBE_ERRORS, 'invalid_probe_error')
            failures += 1
        elif a.reason in ('busy', 'ready'):
            failures, error = 0, None
            reliable = dict(reason=a.reason, mode=a.mode, observed_at=now)
        if prior.get('mode') == 'locked' and a.mode != 'locked':
            require(a.handback, 'handback_required')
        if a.mode == 'exclusive' and prior.get('mode') != 'exclusive':
            require(a.handback, 'handback_required')
        conflicts = prior.get('conflicts', 0)
        deadline = prior.get('cooldown_until')
        if a.reason == 'ready':
            require(not deadline or datetime.fromisoformat(now) >= datetime.fromisoformat(deadline), 'desktop_cooling')
            require(conflicts < 2 or a.handback, 'handback_required')
        if a.reason == 'conflict':
            conflicts += 1
            deadline = (datetime.fromisoformat(now) + timedelta(seconds=120)).isoformat()
        elif a.handback or a.reason == 'ready':
            conflicts = 0
        s['desktop'] = dict(mode=a.mode, reason=a.reason, conflicts=conflicts,
                            probe_error=error, probe_failures=failures, last_reliable=reliable,
                            observed_at=now, cooldown_until=deadline, next_check=text(a.next_step))
        return json.dumps(s['desktop'], ensure_ascii=False)
    if op == 'receipt':
        return receipt(s, binding, sys.stdin.buffer.read().decode('utf-8-sig'))
    if op == 'resolve':
        p = s['pending']
        require(p and p['attempt_id'] == a.attempt and p['job_id'] == a.job, 'wrong_attempt')
        require(a.outcome in ('success', 'failed', 'not_sent'), 'invalid_outcome')
        require(a.outcome != 'not_sent' or not p['job_id'], 'wrong_job')
        if p.get('manual') and a.outcome == 'not_sent':
            require(a.withdrawn, 'manual_withdrawal_required')
        evidence = text(a.evidence)
        s['pending'] = None
        if a.outcome == 'success':
            s['done_inputs'].append([s['index'], p['target'], p['input_version']])
        s['last_outcome'] = a.outcome
        return f'{p["attempt_id"]} {a.outcome}: {evidence}'
    require(not s['pending'], 'submission_pending')
    handoff = s.get('handoff')
    if op == 'handoff':
        require(handoff and handoff['step'] == str(s['index'] + 1), 'no_handoff')
        transitions = {'prepared': ('creating', 'fallback'), 'creating': ('active', 'fallback')}
        require(a.outcome in transitions.get(handoff['status'], ()), 'invalid_transition')
        handoff.update(status=a.outcome, evidence=text(a.evidence))
        return json.dumps(handoff, ensure_ascii=False)
    require(not handoff or handoff['status'] in ('active', 'fallback'), 'handoff_pending')
    if op == 'reserve':
        attempt = text(a.attempt)
        require(attempt not in s['attempts'], 'duplicate_attempt')
        require([s['index'], text(a.target), text(a.input_version)] not in s['done_inputs'],
                'already_submitted')
        s['attempts'].append(attempt)
        s['pending'] = dict(binding=binding, run_id=s['run_id'], step=str(s['index']+1),
                            target=text(a.target), input_version=text(a.input_version),
                            attempt_id=attempt, since=now, job_id=None)
        if a.manual:
            s['pending']['manual'] = True
        return 'submission_pending ' + json.dumps(s['pending'], ensure_ascii=False)
    require(op == 'accept', 'invalid_action')
    require(s.get('last_outcome') not in ('failed', 'not_sent'), 'unsuccessful_attempt')
    evidence = text(a.evidence)
    # Save acceptance and the next goal intent together, before closing the old goal.
    s.pop('handoff', None)
    if a.handoff is not None:
        require(s['index'] + 1 < len(s['phases']), 'no_next_phase')
        s['handoff'] = dict(status='prepared', previous=text(a.handoff), step=str(s['index'] + 2))
    s['accepted'].append(evidence)
    s['index'] += 1
    s.pop('last_outcome', None)
    if s['index'] == len(s['phases']):
        s.update(state='completed', next='Complete')
    else:
        s['next'] = s['phases'][s['index']]
    if s.get('handoff'):
        return evidence + ' → ' + json.dumps(s['handoff'], ensure_ascii=False)
    return evidence


def execute(a, folder, pin):
    binding = digest(str(folder).encode())
    require(a.binding is None or a.binding == binding, 'binding_changed')
    blobs = snapshot(folder)
    base = dict(directory=str(folder), plan_id=pin, binding=binding)
    if a.action == 'init':
        require(not blobs, 'already_exists')
        s = start(a)
    elif STATE not in blobs:
        require(pin or VIEWS[0] in blobs, 'missing_plan')
        require(all(n in blobs for n in VIEWS), 'missing_file')
        require(a.action == 'check', 'read_only')
        require(a.run is None, 'wrong_run')
        return dict(base, status='verified', sha256=digest(blobs[VIEWS[0]]),
                    **legacy(folder, pin, blobs[VIEWS[0]]))
    else:
        require(not set(blobs).difference((*VIEWS, STATE)), 'mode_conflict')
        s = json.loads(blobs[STATE])
        checksum = s.pop('checksum', None)
        require(checksum == state_hash(s), 'invalid_state')
        require(s['version'] == 2 and s['binding'] == binding, 'binding_changed')
        require(s['state'] in ('active', 'paused', 'stopped', 'completed')
                and 0 <= s['index'] == len(s['accepted']) <= len(s['phases'])
                and (s['index'] == len(s['phases'])) == (s['state'] == 'completed')
                and s['revision'] == len(s['log']), 'invalid_state')
        if s['pending'] is not None:
            p = s['pending']
            require(p['binding'] == binding and p['run_id'] == s['run_id']
                    and p['step'] == str(s['index']+1) and p['attempt_id'] in s['attempts'],
                    'invalid_state')
        if a.run is not None:
            require(a.run == s['run_id'], 'wrong_run')
        if a.action != 'check':
            require(a.binding and a.run, 'wrong_run')
            require(a.revision == s['revision'], 'revision_conflict')
        try:
            check_views(s, blobs, a.action == 'repair')
        except Refusal as e:
            if str(e) == 'repair_needed':
                return dict(base, status='repair_needed', run_id=s['run_id'], revision=s['revision'])
            raise
        if a.action in ('check', 'closeout'):
            result = dict(base, status='saved' if a.action == 'closeout' else 'verified',
                          sha256=digest(blobs[VIEWS[0]]), **summary(s))
            if a.action == 'closeout' or s['state'] in ('completed', 'stopped'):
                result['closeout'] = closeout(a, folder, s, blobs)
            return result
    if a.action != 'repair':
        now = datetime.now(timezone.utc).isoformat()
        detail = s['goal'] if a.action == 'init' else update(s, binding, a, now)
        s['revision'] += 1
        s['log'].append(f'- {now} [{s["revision"]}] {a.action}: {detail}')
        s.update(binding=binding, previous=hashes(blobs))
        require(snapshot(folder) == blobs, 'file_conflict')
        s['checksum'] = state_hash(s)
        atomic(folder / STATE, json.dumps(s, ensure_ascii=False, indent=2).encode())
    for name, data in render(s).items():
        if blobs.get(name) != data:
            path = folder / name
            require((path.read_bytes() if exists(path) else None) == blobs.get(name), 'file_conflict')
            atomic(path, data)
    check_views(s, snapshot(folder))
    return dict(base, status='saved', sha256=digest(render(s)[VIEWS[0]]), **summary(s))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices='init check note finding desktop reserve receipt resolve accept handoff pause resume stop repair closeout'.split())
    parser.add_argument('--handoff')
    parser.add_argument('--coordinated', action='store_true')
    parser.add_argument('--after', type=int)
    parser.add_argument('--goal-status')
    parser.add_argument('--schedule-status')
    for opt in 'root plan binding run goal note next-step attempt target input-version evidence job outcome'.split():
        parser.add_argument('--' + opt)
    parser.add_argument('--mode')
    parser.add_argument('--reason')
    parser.add_argument('--probe-error')
    parser.add_argument('--handback', action='store_true')
    parser.add_argument('--manual', action='store_true')
    parser.add_argument('--withdrawn', action='store_true')
    parser.add_argument('--revision', type=int)
    parser.add_argument('--phase', action='append')
    a = parser.parse_args()
    require(not a.coordinated or a.action == 'desktop', 'invalid_action')
    require(a.action == 'closeout' or (a.after is None and a.goal_status is None and a.schedule_status is None),
            'invalid_action')
    require(a.probe_error is None or (a.action == 'desktop' and a.reason == 'unknown'), 'invalid_action')
    require(a.handoff is None or a.action == 'accept', 'invalid_action')
    require(not a.manual or a.action == 'reserve', 'invalid_action')
    require(not a.withdrawn or (a.action == 'resolve' and a.outcome == 'not_sent'), 'invalid_action')
    require(not (a.mode or a.reason or a.handback) or a.action == 'desktop', 'invalid_action')
    if a.action == 'init':
        require(not any((a.binding, a.run, a.revision is not None)), 'invalid_selector')
        require(a.goal and a.phase, 'missing_goal_or_phases')
        for value in [a.goal, *a.phase]:
            text(value)
    folder, pin = select(a)
    lock = folder / '.plan-relay.lock'
    if a.action == 'check':
        require(not exists(lock), 'busy')
        before = snapshot(folder)
        result = execute(a, folder, pin)
        require(not exists(lock) and before == snapshot(folder), 'file_conflict')
        return result
    try:
        lock.mkdir()
    except FileExistsError:
        raise Refusal('busy')
    try:
        return execute(a, folder, pin)
    finally:
        lock.rmdir()


if __name__ == '__main__':
    try:
        result = main()
    except Refusal as exc:
        result = dict(status=str(exc))
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, OverflowError):
        result = dict(status='check_failed')
    print(json.dumps(result, ensure_ascii=True, separators=(',', ':')))
    sys.exit(0 if result['status'] in ('verified', 'saved') else 1)
