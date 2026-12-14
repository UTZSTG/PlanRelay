# Copyright (c) 2026 UTZSTG
# SPDX-License-Identifier: GPL-3.0-only
# Read-only adapter for the installed planning-with-files PowerShell helpers.
[CmdletBinding()]
param(
    [string]$PlanningSkill = (Join-Path (Split-Path (Split-Path $PSScriptRoot)) 'planning-with-files'),
    [string]$ExpectedBinding
)
$ErrorActionPreference = 'Stop'
function Refuse([string]$Reason) {
    @{status=$Reason} | ConvertTo-Json -Compress
    exit 1
}
function InspectPath([string]$Path) {
    try { $item = Get-Item -LiteralPath $Path -Force -ErrorAction Stop }
    catch [System.Management.Automation.ItemNotFoundException] { return $null }
    if ($item -and ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) { Refuse 'unsafe_path' }
    return $item
}
try {
    $root = (Get-Location).Path
    if ($env:PWF_PLAN_ROOT) {
        if (-not [IO.Path]::IsPathFullyQualified($env:PWF_PLAN_ROOT)) { Refuse 'invalid_selector' }
        $root = $env:PWF_PLAN_ROOT
    }
    $project = InspectPath $root
    if (!$project.PSIsContainer) { Refuse 'invalid_selector' }
    $root = $project.FullName.TrimEnd('\','/')
    if ($root.Length -lt 3) { Refuse 'invalid_selector' }
    $plans = Join-Path $root '.planning'
    $null = InspectPath $plans
    $resolve = Join-Path $PlanningSkill 'scripts/resolve-plan-dir.ps1'
    $check = Join-Path $PlanningSkill 'scripts/check-complete.ps1'
    if (!(Test-Path -LiteralPath $resolve -PathType Leaf) -or !(Test-Path -LiteralPath $check -PathType Leaf)) { Refuse 'dependency_missing' }
    if (!$env:PLAN_ID) {
        $probe = & $resolve -CheckAmbiguity
        if ($probe -eq 'PWF_PLAN_AMBIGUOUS_V1') { Refuse 'ambiguous' }
        if ($LASTEXITCODE -ne 0 -or $probe) { Refuse 'unresolved' }
    }
    # A stale pointer can fall through to a different plan in the native resolver.
    $pointer = if (!$env:PLAN_ID) { InspectPath (Join-Path $plans '.active_plan') }
    $dir = & $resolve
    if ($LASTEXITCODE -ne 0 -or $dir -is [array]) { Refuse 'unresolved' }
    if ($pointer) {
        if ($pointer.PSIsContainer -or !$dir) { Refuse 'unresolved' }
        $selected = [string](Get-Content -LiteralPath $pointer.FullName -Raw -Encoding utf8)
        if ($selected.Trim() -cne (Split-Path $dir -Leaf)) { Refuse 'unresolved' }
    }
    if (!$dir) {
        if ($env:PLAN_ID) { Refuse 'invalid_selector' }
        if (Test-Path -LiteralPath $plans) {
            foreach ($child in Get-ChildItem -LiteralPath $plans -Directory -Force) {
                if (($child.Attributes -band [IO.FileAttributes]::ReparsePoint) -or (Test-Path -LiteralPath (Join-Path $child.FullName 'task_plan.md'))) { Refuse 'unresolved' }
            }
        }
        $dir = $root
        $id = $null
        $stampName = '.plan-attestation'
    } else {
        $dir = (InspectPath $dir).FullName
        $id = Split-Path $dir -Leaf
        if ((Split-Path $dir) -ne $plans -or ($env:PLAN_ID -and $id -ne $env:PLAN_ID)) { Refuse 'invalid_selector' }
        $stampName = '.attestation'
    }
    $binding = [Convert]::ToHexString([Security.Cryptography.SHA256]::HashData([Text.Encoding]::UTF8.GetBytes($dir))).ToLowerInvariant()
    if ($ExpectedBinding -and $binding -ne $ExpectedBinding) { Refuse 'binding_changed' }
    foreach ($name in 'task_plan.md','progress.md','findings.md') {
        $file = InspectPath (Join-Path $dir $name)
        if (!$file -or $file.PSIsContainer) {
            if (!$id -and $name -eq 'task_plan.md') { Refuse 'missing_plan' }
            Refuse 'missing_file'
        }
    }
    $mode = 'legacy'
    $marker = InspectPath (Join-Path $dir '.mode')
    if ($marker) {
        $tokens = ((Get-Content -LiteralPath $marker.FullName -Raw -Encoding utf8) -split '\s+')
        foreach ($token in $tokens) {
            if ($token -and $token -cnotin 'gate','autonomous','inject-smart','plan-guard-off') { Refuse 'unsupported_mode' }
        }
        if ($tokens -ccontains 'autonomous') { $mode='autonomous' }
        if ($tokens -ccontains 'gate') { $mode='gated' }
    }
    $plan = Join-Path $dir 'task_plan.md'
    $hash = (Get-FileHash -LiteralPath $plan -Algorithm SHA256).Hash.ToLowerInvariant()
    $stamp = InspectPath (Join-Path $dir $stampName)
    if ($stamp) {
        if ((Get-Content -LiteralPath $stamp.FullName -Raw -Encoding ascii).Trim() -ne $hash) { Refuse 'attestation_mismatch' }
    } elseif ($mode -ne 'legacy') { Refuse 'attestation_missing' }
    $result = & $check -Validate -PlanFile ([WildcardPattern]::Escape($plan))
    if ($LASTEXITCODE -ne 0 -or $result -notmatch 'Plan format valid') { Refuse 'invalid_format' }
    if ((Get-FileHash -LiteralPath $plan).Hash -ne $hash) { Refuse 'plan_changed' }
    [ordered]@{status='verified'; directory=$dir; plan_id=$id; binding=$binding; mode=$mode; attested=[bool]$stamp; sha256=$hash} | ConvertTo-Json -Compress
    exit 0
} catch { Refuse 'check_failed' }
