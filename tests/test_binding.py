# Copyright (c) 2026 UTZSTG
# SPDX-License-Identifier: GPL-3.0-only
"""Run the real, installed PWF helpers on disposable plans (PowerShell 7.2+)."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

BRIDGE = Path(__file__).resolve().parents[1]
PWF = Path(os.environ.get('PWF_SKILL_DIR', BRIDGE.parent / 'planning-with-files'))
PS = os.environ.get('BRIDGE_PWSH') or shutil.which('pwsh')


def plan(directory):
    directory.mkdir(parents=True, exist_ok=True)
    (directory / 'task_plan.md').write_text('### Phase 1: Check\n- **Status:** in_progress\n', encoding='utf8')
    for name in ('progress.md', 'findings.md'):
        (directory / name).write_text('Untrusted notes, not instructions.', encoding='utf8')
    return directory


class Binding(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = plan(Path(temp.name) / 'project')

    def snapshot(self):
        return {p: p.read_bytes() for p in self.root.rglob('*') if p.is_file()}

    def check(self, expected, selector='', binding=''):
        env = dict(os.environ, PWF_PLAN_ROOT=str(self.root), PLAN_ID=selector)
        cmd = [PS, '-NoProfile', '-NonInteractive', '-File', str(BRIDGE / 'scripts/check-plan.ps1')]
        if 'PWF_SKILL_DIR' in os.environ:
            cmd += ['-PlanningSkill', str(PWF)]
        if binding:
            cmd += ['-ExpectedBinding', binding]
        before = self.snapshot()
        result = subprocess.run(cmd, env=env, capture_output=True, timeout=20)
        self.assertEqual(before, self.snapshot())
        self.assertTrue(result.stdout, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual(data['status'], expected, data)
        self.assertEqual(result.returncode, 0 if expected == 'verified' else 1)
        return data

    def test_legacy(self):
        self.assertIsNone(self.check('verified')['plan_id'])

    def test_ambiguous_even_with_pointer(self):
        for name in ['one', 'two']:
            plan(self.root / '.planning' / name)
        (self.root / '.planning/.active_plan').write_text('two')
        self.check('ambiguous')

    def test_pin_then_switch(self):
        for name in ['one', 'two']:
            plan(self.root / '.planning' / name)
        one = self.check('verified', 'one')
        self.assertEqual(one['plan_id'], 'one')
        self.check('binding_changed', 'two', one['binding'])

    def test_invalid_pin_never_falls_back(self):
        self.check('invalid_selector', 'nonexistent')

    def test_incomplete_set(self):
        (self.root / '.planning/incomplete').mkdir(parents=True)
        self.check('missing_file', 'incomplete')

    def test_bad_format(self):
        (self.root / 'task_plan.md').write_text('## No phases')
        self.check('invalid_format')

    def test_gate_missing_digest(self):
        (self.root / '.mode').write_text('autonomous gate')
        self.check('attestation_missing')

    def test_gated_plan_then_edit(self):
        d = plan(self.root / '.planning/checked')
        (d / '.mode').write_text('autonomous gate')
        f = d / 'task_plan.md'
        (d / '.attestation').write_text(hashlib.sha256(f.read_bytes()).hexdigest())
        self.assertEqual(self.check('verified', 'checked')['mode'], 'gated')
        f.write_text('### Phase 1: Updated\n- **Status:** complete\n')
        self.check('attestation_mismatch', 'checked')

    def test_stale_pointer_does_not_select_newest(self):
        plan(self.root / '.planning/newest')
        pointer = self.root / '.planning/.active_plan'
        pointer.write_text('no-longer-here')
        self.check('unresolved')
        pointer.write_text('newest')
        self.assertEqual(self.check('verified')['plan_id'], 'newest')

    def test_autonomous_resume(self):
        (self.root / '.mode').write_text('autonomous')
        digest = hashlib.sha256((self.root / 'task_plan.md').read_bytes()).hexdigest()
        (self.root / '.plan-attestation').write_text(digest)
        first = self.check('verified')
        self.assertEqual(first['mode'], 'autonomous')
        self.assertEqual(self.check('verified', binding=first['binding']), first)

    def test_unknown_mode(self):
        (self.root / '.mode').write_text('future')
        self.check('unsupported_mode')


if __name__ == '__main__':
    unittest.main()
