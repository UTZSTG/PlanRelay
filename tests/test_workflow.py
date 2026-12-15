# Copyright (c) 2026 UTZSTG
# SPDX-License-Identifier: GPL-3.0-only
"""Black-box subprocess tests. The isolated runtime contains only relay.py."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


class Workflow(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.cli = self.root / 'plan-relay/scripts/relay.py'
        self.cli.parent.mkdir(parents=True)
        shutil.copyfile(Path(__file__).resolve().parents[1] / 'scripts/relay.py', self.cli)
        self.project = self.root / 'project [中文]'
        self.project.mkdir()
        self.args = []

    def call(self, op, *opts, status='saved', stdin=None, args=None):
        cmd = [sys.executable, '-I', '-B', '-X', 'utf8', str(self.cli), op,
               *(self.args if args is None else args), *opts]
        env = dict(os.environ, PLAN_ID='', PWF_PLAN_ROOT='', PATH='', CODEX_HOME=str(self.root))
        result = subprocess.run(cmd, input=stdin, encoding='utf8', capture_output=True,
                                cwd=self.project, env=env, timeout=10)
        self.assertTrue(result.stdout, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual(data['status'], status, data)
        self.assertEqual(result.returncode, int(status not in ('verified', 'saved')))
        if status == 'saved':
            self.args = ['--binding', data['binding'], '--run', data['run_id'],
                         '--revision', str(data['revision'])]
        return data

    def init(self, *opts):
        return self.call('init', '--goal', '验收', '--phase', '执行', '--phase', '复核', *opts, args=[])

    def reserve(self, attempt='a', **kw):
        return self.call('reserve', '--attempt', attempt, '--target', 'lab', '--input-version', 'v1', **kw)

    def event(self, pending):
        return {**{k: pending[k] for k in ('binding', 'run_id', 'step', 'target', 'input_version', 'attempt_id')},
                'event_id': 'e1', 'observed_at': datetime.now(timezone.utc).isoformat(),
                'effect': 'running', 'window': None, 'job_id': 'j1', 'evidence': 'log:2', 'next_check': None}

    def test_closeout_is_separate_and_revision_bound(self):
        self.init()
        opts = ('--goal-status', 'released', '--schedule-status', 'none', '--after', '0',
                '--evidence', 'matched completion and empty slot')
        self.call('closeout', *opts, status='not_terminal')
        self.call('accept', '--evidence', 'done')
        end = self.call('accept', '--evidence', 'verified')
        self.assertIsNone(end['step'])
        original = {f: f.read_bytes() for f in self.project.iterdir()}
        self.call('closeout', *opts, '--revision', '1', status='revision_conflict')
        self.call('closeout', *opts, '--run', 'other', status='wrong_run')
        self.call('closeout', *opts, '--goal-status', 'active', status='invalid_closeout')
        saved = self.call('closeout', *opts)
        self.assertEqual(saved['revision'], end['revision'])
        self.assertEqual(saved['closeout']['count'], 1)
        self.call('closeout', *opts, status='closeout_conflict')
        self.call('note', '--note', 'too late', status='closed')
        self.call('closeout', '--after', '1', '--goal-status', 'released', '--schedule-status', 'none',
                  '--evidence', 'user confirmed no prompts')
        got = self.call('check', status='verified')
        self.assertEqual(got['closeout']['count'], 2)
        self.assertEqual(got['closeout']['last']['evidence'], 'user confirmed no prompts')
        self.assertEqual(got['state'], 'completed')
        self.assertEqual({f: f.read_bytes() for f in original}, original)
        path = self.project / ('closeout-' + end['run_id'] + '.json')
        receipt = json.loads(path.read_bytes())
        self.assertEqual(receipt['events'][0]['evidence'], opts[-1])
        receipt['events'][0]['evidence'] = 'changed outside relay'
        path.write_text(json.dumps(receipt), encoding='utf8')
        self.call('closeout', *opts, '--after', '2', status='invalid_closeout')

    def test_terminal_summary_after_handoff_is_not_a_new_step(self):
        self.init()
        self.call('accept', '--evidence', 'checked', '--handoff', 'first')
        self.call('handoff', '--outcome', 'creating', '--evidence', 'completed, empty')
        self.call('handoff', '--outcome', 'active', '--evidence', 'second')
        self.call('accept', '--evidence', 'verified')
        end = self.call('check', status='verified')
        self.assertEqual(end['closeout'], {'count': 0, 'last': None})
        self.assertTrue(all(end[k] is None for k in ('step', 'phase', 'handoff', 'pending')))
        self.call('handoff', '--outcome', 'creating', '--evidence', 'unexpected', status='closed')

    def test_stopped_closeout_preserves_pending(self):
        self.init()
        pending = self.reserve()['pending']
        self.call('stop')
        self.call('closeout', '--goal-status', 'unknown', '--schedule-status', 'cleanup_pending',
                  '--after', '0', '--evidence', 'no confirmation')
        got = self.call('check', status='verified')
        self.assertEqual(got['pending'], pending)
        self.assertEqual(got['closeout']['last']['schedule_status'], 'cleanup_pending')
        self.call('resume', status='closed')

    def test_coordinated_conflict_requires_lock_and_cooldown(self):
        self.init()
        opts = ('--coordinated', '--next-step', 'wait', '--reason', 'conflict', '--mode')
        self.call('desktop', *opts, 'auto', status='lock_required')
        lock = self.call('desktop', *opts, 'locked')['desktop']
        self.call('desktop', *opts, 'auto', '--reason', 'busy', '--handback', status='desktop_cooling')
        self.call('desktop', *opts, 'auto', '--reason', 'ready', status='handback_required')
        self.assertEqual(self.call('check', status='verified')['desktop'], lock)

    def test_check_rejects_wrong_run(self):
        self.init()
        self.call('check', '--run', 'other', status='wrong_run')

    def test_handoff_checkpoint_and_replay(self):
        self.assertEqual(self.init()['phase'], '执行')
        data = self.call('accept', '--evidence', 'verified', '--handoff', 'old-id')
        self.assertEqual(data['handoff'], dict(previous='old-id', step='2', status='prepared'))
        self.assertEqual(self.call('note', '--note', 'saved', '--next-step', 'inspect')['phase'], '复核')
        self.reserve(status='handoff_pending')
        self.call('accept', '--evidence', 'too soon', status='handoff_pending')
        opts = ('--evidence', 'checked', '--outcome')
        self.call('handoff', *opts, 'active', status='invalid_transition')
        old = self.args.copy()
        self.call('handoff', *opts, 'creating')
        self.call('handoff', *opts, 'creating', args=old, status='revision_conflict')
        self.call('handoff', *opts, 'creating', status='invalid_transition')
        self.call('pause')
        self.call('handoff', *opts, 'active', status='paused')
        self.call('resume')
        self.assertEqual(self.call('check', status='verified')['handoff']['status'], 'creating')
        self.call('handoff', *opts, 'active')
        self.call('handoff', *opts, 'active', status='invalid_transition')
        self.call('accept', '--evidence', 'ok', '--handoff', 'extra', status='no_next_phase')
        end = self.call('accept', '--evidence', 'ok')
        self.assertEqual(end['state'], 'completed')
        self.assertIsNone(end['phase'])
        self.assertIsNone(end['handoff'])

    def test_handoff_fallback_and_stop(self):
        self.init()
        self.call('handoff', '--outcome', 'creating', status='no_handoff')
        self.call('accept', '--handoff', 'old', status='invalid_text')
        self.call('accept', '--evidence', 'ok', '--handoff', 'old')
        self.call('handoff', '--outcome', 'fallback', status='invalid_text')
        self.call('handoff', '--outcome', 'fallback', '--evidence', 'messages only')
        self.reserve()
        self.call('stop')
        self.call('handoff', '--outcome', 'creating', status='closed')

    def test_pending_manual_blocks_goal_switch(self):
        self.init()
        self.call('reserve', '--attempt', 'a', '--target', 'lab', '--input-version', 'v1', '--manual')
        self.call('accept', '--evidence', 'pasted', '--handoff', 'old', status='submission_pending')
        self.assertIsNone(self.call('check', status='verified')['handoff'])

    def test_probe_failure_is_not_a_conflict(self):
        self.init()
        opts = ('--mode', 'auto', '--next-step', 'wait', '--reason')
        prior = self.call('desktop', *opts, 'busy')['desktop']['last_reliable']
        self.assertEqual(prior['reason'], 'busy')
        conflict = self.call('desktop', *opts, 'conflict')['desktop']
        for n, code in enumerate(('no_foreground', 'not_input_desktop'), 1):
            result = self.call('desktop', *opts, 'unknown', '--probe-error', code)
            self.assertIsNone(result['pending'])
            desktop = self.call('check', status='verified')['desktop']
            self.assertEqual(desktop['probe_failures'], n)
            self.assertEqual(desktop['probe_error'], code)
            self.assertEqual(desktop['last_reliable'], prior)
            self.assertEqual(desktop['conflicts'], 1)
            self.assertEqual(desktop['cooldown_until'], conflict['cooldown_until'])
        self.call('desktop', *opts, 'ready', status='desktop_cooling')
        busy = self.call('desktop', *opts, 'busy')['desktop']
        self.assertEqual(busy['probe_failures'], 0)
        self.assertIsNone(busy['probe_error'])
        self.assertEqual(busy['conflicts'], 1)

    def test_unknown_compatibility_and_manual_pending(self):
        self.init()
        pending = self.call('reserve', '--attempt', 'a', '--target', 'lab', '--input-version', '1', '--manual')['pending']
        opts = ('--mode', 'auto', '--next-step', 'check', '--reason')
        self.call('desktop', *opts, 'unknown', '--probe-error', 'bad', status='invalid_probe_error')
        self.call('desktop', *opts, 'ready', '--probe-error', 'no_foreground', status='invalid_action')
        record = self.call('desktop', *opts, 'unknown')['desktop']
        self.assertEqual(record['probe_error'], 'unspecified')
        self.assertEqual(record['conflicts'], 0)
        self.assertIsNone(record['last_reliable'])
        self.assertEqual(self.call('desktop', *opts, 'user')['desktop']['probe_failures'], 1)
        ready = self.call('desktop', *opts, 'ready')
        self.assertEqual(ready['desktop']['probe_failures'], 0)
        self.assertEqual(ready['pending'], pending)

    def test_first_coordinated_conflict_preserves_manual_job(self):
        self.init()
        p = self.call('reserve', '--attempt', 'a', '--target', 'lab', '--input-version', 'v1', '--manual')['pending']
        pending = self.call('receipt', stdin=json.dumps(self.event(p)))['pending']
        self.assertTrue(pending['manual'])
        self.assertEqual(pending['job_id'], 'j1')
        opts = ('--next-step', 'wait for handback', '--mode')
        self.call('desktop', *opts, 'locked', '--reason', 'conflict')
        first = self.call('check', status='verified')
        self.assertEqual(first['pending'], pending)
        lock = first['desktop']
        self.assertEqual((lock['mode'], lock['reason'], lock['conflicts']), ('locked', 'conflict', 1))
        delta = datetime.fromisoformat(lock['cooldown_until']) - datetime.fromisoformat(lock['observed_at'])
        self.assertEqual(delta.total_seconds(), 120)
        for op in ('pause', 'resume'):
            state = self.call(op)
            self.assertEqual(state['desktop'], lock)
            self.assertEqual(state['pending'], pending)
        self.call('desktop', *opts, 'locked', '--reason', 'unknown', '--probe-error', 'no_foreground')
        self.call('desktop', *opts, 'auto', '--reason', 'busy', status='handback_required')
        self.call('desktop', *opts, 'auto', '--reason', 'ready', '--handback', status='desktop_cooling')
        state = self.call('check', status='verified')
        for key in ('mode', 'conflicts', 'cooldown_until'):
            self.assertEqual(state['desktop'][key], lock[key])
        self.assertEqual(state['desktop']['reason'], 'unknown')
        self.assertEqual(state['pending'], pending)
        self.reserve('b', status='submission_pending')

    def test_desktop_wait_and_control(self):
        self.assertIsNone(self.init()['desktop'])
        def record(mode, *extra, status='saved'):
            return self.call('desktop', '--mode', mode, '--reason', 'conflict',
                             '--next-step', 'wait for handback', *extra, status=status)
        self.assertIsNone(record('auto')['pending'])
        self.assertEqual(record('locked')['desktop']['conflicts'], 2)
        self.call('pause')
        self.assertEqual(self.call('resume')['desktop']['mode'], 'locked')
        record('auto', status='handback_required')
        record('auto', '--handback')
        record('exclusive', status='handback_required')
        self.assertEqual(record('exclusive', '--handback')['desktop']['mode'], 'exclusive')

    def test_conflict_cooldown_survives_busy(self):
        self.init()
        opts = ('--mode', 'auto', '--next-step', 'wait', '--reason')
        first = self.call('desktop', *opts, 'conflict')['desktop']
        until = first['cooldown_until']
        delta = datetime.fromisoformat(until) - datetime.fromisoformat(first['observed_at'])
        self.assertEqual(delta.total_seconds(), 120)
        self.assertEqual(self.call('desktop', *opts, 'busy')['desktop']['cooldown_until'], until)
        self.call('desktop', *opts, 'ready', status='desktop_cooling')

    def test_manual_handoff_survives_observation(self):
        self.init()
        p = self.call('reserve', '--attempt', 'a', '--target', 'lab', '--input-version', 'v1', '--manual')['pending']
        self.assertTrue(p['manual'])
        event = dict(self.event(p), effect='observed', job_id=None)
        self.call('receipt', stdin=json.dumps(event))
        self.call('desktop', '--mode', 'auto', '--reason', 'ready', '--next-step', 'verify')
        self.assertTrue(self.call('check', status='verified')['pending']['manual'])
        self.reserve('b', status='submission_pending')
        opts = ('--attempt', 'a', '--outcome', 'not_sent', '--evidence', 'cancelled and checked')
        self.call('resolve', *opts, status='manual_withdrawal_required')
        self.call('resolve', *opts, '--withdrawn')
        self.reserve('b')

    def test_manual_receipt_then_verified_job(self):
        self.init()
        p = self.reserve()['pending']
        event = dict(self.event(p), effect='manual', job_id=None)
        self.assertTrue(self.call('receipt', stdin=json.dumps(event))['pending']['manual'])
        self.call('receipt', stdin=json.dumps(dict(self.event(p), event_id='e2')))
        self.call('resolve', '--attempt', 'a', '--outcome', 'success', '--job', 'j1', '--evidence', 'exit 0')
        self.reserve('b', status='already_submitted')

    def test_independent_end_to_end(self):
        self.init()
        self.call('note', '--note', 'ready', '--next-step', 'check output')
        self.call('finding', '--note', '日志已核实')
        p = self.reserve()['pending']
        self.assertEqual(self.call('check', status='verified', args=[])['pending'], p)
        self.reserve('b', status='submission_pending')
        self.call('accept', '--evidence', 'UI', status='submission_pending')
        data = json.dumps(self.event(p))
        self.call('receipt', stdin=data)
        self.call('receipt', stdin=data, status='duplicate_event')
        self.call('resolve', '--attempt', 'a', '--outcome', 'success', '--job', 'j1', '--evidence', 'exit 0')
        self.reserve('b', status='already_submitted')
        self.assertEqual(self.call('accept', '--evidence', 'verified job j1')['step'], '2')
        self.call('accept', status='invalid_text')
        self.assertEqual(self.call('accept', '--evidence', 'review OK')['state'], 'completed')
        self.reserve(status='closed')
        self.assertEqual((self.project / 'task_plan.md').read_text('utf8').count('**Status:** complete'), 2)
        self.assertIn('日志已核实', (self.project / 'findings.md').read_text('utf8'))

    def test_receipt_mismatch(self):
        self.init()
        event = self.event(self.reserve()['pending'])
        for key in ('binding', 'run_id', 'step', 'target', 'input_version', 'attempt_id'):
            self.call('receipt', stdin=json.dumps({**event, key: 'other'}), status='wrong_attempt')
        self.call('receipt', stdin=json.dumps(dict(event, observed_at='2001-01-01T01:00:00Z')), status='stale_event')
        self.call('receipt', stdin=json.dumps(event))
        self.call('receipt', stdin=json.dumps(dict(event, event_id='e2', job_id='j2')), status='wrong_job')
        self.call('resolve', '--attempt', 'a', '--job', 'j2', status='wrong_attempt')

    def test_pause_stop_pending(self):
        self.init()
        pending = self.reserve()['pending']
        self.call('pause')
        self.call('receipt', stdin=json.dumps(self.event(pending)), status='paused')
        self.assertEqual(self.call('resume')['pending'], pending)
        self.call('stop')
        self.call('resume', status='closed')
        self.assertEqual(self.call('check', status='verified')['pending'], pending)

    def test_retry_after_confirmed_failure(self):
        self.init()
        self.reserve()
        self.call('resolve', '--attempt', 'a', '--outcome', 'failed', '--evidence', 'exit 1')
        self.call('accept', '--evidence', 'wrong', status='unsuccessful_attempt')
        self.reserve(status='duplicate_attempt')
        self.reserve('retry')

    def test_conflicts(self):
        self.init()
        old = self.args.copy()
        self.call('note', '--note', 'change')
        self.reserve(status='revision_conflict', args=old)
        self.reserve(status='wrong_run', args=[])
        lock = self.project / '.plan-relay.lock'
        lock.mkdir()
        self.reserve(status='busy')
        lock.rmdir()
        f = self.project / 'progress.md'
        f.write_text('external')
        self.reserve(status='file_conflict')
        self.call('repair', status='file_conflict')
        self.assertEqual(f.read_text(), 'external')

    def test_modified_state_never_allows_resubmission(self):
        self.init()
        self.reserve()
        path = self.project / '.plan-relay.json'
        state = json.loads(path.read_text('utf8'))
        state['pending'] = None
        path.write_text(json.dumps(state), encoding='utf8')
        self.reserve('other', status='invalid_state')
        self.call('repair', status='invalid_state')

    def test_ui_observation_is_not_completion(self):
        self.init()
        event = dict(self.event(self.reserve()['pending']), effect='observed', job_id=None)
        self.call('receipt', stdin=json.dumps(event))
        self.call('accept', '--evidence', 'clicked', status='submission_pending')
        self.call('resolve', '--attempt', 'a', '--outcome', 'success', status='invalid_text')
        self.call('resolve', '--attempt', 'a', '--outcome', 'not_sent', '--evidence', 'confirmed by operator')
        self.reserve('b')

    def test_interrupted_projection(self):
        self.init()
        path = self.project / 'progress.md'
        old = path.read_bytes()
        self.reserve()
        path.write_bytes(old)
        self.call('check', status='repair_needed')
        self.call('repair')
        self.assertIn('submission_pending', path.read_text('utf8'))
        self.reserve('b', status='submission_pending')

    def test_selection(self):
        first = self.init('--plan', 'one')
        self.init('--plan', 'two')
        self.call('check', status='ambiguous', args=[])
        self.call('check', '--plan', 'two', '--binding', first['binding'], status='binding_changed', args=[])
        self.call('check', '--plan', '../oops', status='invalid_selector', args=[])
        self.call('init', '--plan', 'one', '--goal', 'X', '--phase', 'Y', status='already_exists', args=[])

    def test_read_only_legacy(self):
        for name in ('task_plan.md', 'findings.md', 'progress.md'):
            (self.project / name).write_text('### Phase 1: Test\n- **Status:** in_progress\n')
        self.assertFalse(self.call('check', status='verified')['writable'])
        self.call('check', '--run', 'other', status='wrong_run')
        self.call('note', '--note', 'x', status='read_only')
        self.call('init', '--goal', 'x', '--phase', 'y', status='already_exists')


if __name__ == '__main__':
    unittest.main()
