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
        self.call('note', '--note', 'x', status='read_only')
        self.call('init', '--goal', 'x', '--phase', 'y', status='already_exists')


if __name__ == '__main__':
    unittest.main()
