# Copyright (c) 2026 UTZSTG
# SPDX-License-Identifier: GPL-3.0-only
# Read-only compatibility entry point. No upstream installation is needed.
[CmdletBinding()]
param([string]$ExpectedBinding)
$ErrorActionPreference = 'Stop'
$arguments = @('-I', '-B', '-X', 'utf8', (Join-Path $PSScriptRoot 'relay.py'), 'check')
if ($ExpectedBinding) { $arguments += @('--binding', $ExpectedBinding) }
try {
    & python @arguments
    exit $LASTEXITCODE
} catch {
    '{"status":"runtime_error"}'
    exit 1
}
