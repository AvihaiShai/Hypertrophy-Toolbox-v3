#Requires -Version 7.0
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$repoRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../../..'))
$expectedSource = Join-Path $repoRoot 'e2e/scripts/integrated_review'
if ($PSScriptRoot -ne $expectedSource -or -not (Test-Path -LiteralPath (Join-Path $repoRoot 'CLAUDE.md') -PathType Leaf)) {
    throw 'Run this script from e2e/scripts/integrated_review in the repository.'
}

# The matrix launcher hash selects a working directory beside the original probes.
$hashes = [ordered]@{
    'ordinary-browser.cjs' = '554c8827baaff411b7ab6852e3207a85250a69cc269b5d2ff0d1b9c4269635a3'
    'matrix-preparation/run-matrix.py' = '162b691ba54a71d475d5abb79b6912c14c42c82d5a3992d9ae5ee29bdc45e0a2'
    'matrix-preparation/matrix.cjs' = '61760c1c2a2de3b5ec7602fdb119df255217cb201c6520889a8daad367c08cc5'
    'matrix-preparation/routes.cjs' = 'd05465c3338e3458f485d2b2868d93140b9f62c1f3ad897cf7814e2090f1a30e'
    'matrix-preparation/glyphs.cjs' = '4b5343954dae251fb7bdb77eadc68abbb844759ebc3b1fc10f80fd528a62870a'
    'matrix-preparation/witnesses.cjs' = 'e6a39334c1f9c8809ba2da9c601d9edec90bdc70b5267cfaabbc3d6dff58a4b1'
    'matrix-preparation/source-audit.cjs' = '2d032f25662f63fd81c01ef6484a8712b82a5231ff28287f3d446efc496c5383'
}

$output = Join-Path $repoRoot 'artifacts/design-736'
$launcherHash = $hashes['matrix-preparation/run-matrix.py']
$matrixRelativePath = 'step5-review/matrix-preparation-' + $launcherHash.Substring(0, 12)
$matrix = Join-Path $output $matrixRelativePath
$directories = @(
    (Join-Path $repoRoot 'artifacts')
    $output
    (Join-Path $output 'step5-review')
    $matrix
)

function Assert-OrdinaryItem($item, [bool] $directory) {
    if ($null -ne $item -and (
        $item.PSIsContainer -ne $directory -or
        ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)
    )) {
        throw "Expected an ordinary filesystem item at $($item.FullName)."
    }
}

function Assert-ExpectedHash([string] $file, [string] $expected) {
    $actual = (Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash
    if ($actual -ne $expected) {
        throw "Qualified probe differs at $file. Preserve that file and use a clean checkout."
    }
}

# Check all sources and existing destinations before copying any files.
foreach ($directory in $directories) {
    Assert-OrdinaryItem (Get-Item -LiteralPath $directory -Force -ErrorAction SilentlyContinue) $true
}
foreach ($relativePath in $hashes.Keys) {
    $source = Join-Path $PSScriptRoot $relativePath
    $destination = Join-Path $output ($relativePath -replace '^matrix-preparation/', "$matrixRelativePath/")
    Assert-OrdinaryItem (Get-Item -LiteralPath $source -Force) $false
    Assert-ExpectedHash $source $hashes[$relativePath]
    $existing = Get-Item -LiteralPath $destination -Force -ErrorAction SilentlyContinue
    if ($null -ne $existing) {
        Assert-OrdinaryItem $existing $false
        Assert-ExpectedHash $destination $hashes[$relativePath]
    }
}

[void] [IO.Directory]::CreateDirectory($matrix)
foreach ($relativePath in $hashes.Keys) {
    $source = Join-Path $PSScriptRoot $relativePath
    $destination = Join-Path $output ($relativePath -replace '^matrix-preparation/', "$matrixRelativePath/")
    if (-not (Test-Path -LiteralPath $destination -PathType Leaf)) {
        [IO.File]::Copy($source, $destination, $false)
    }
    Assert-ExpectedHash $destination $hashes[$relativePath]
}

$matrix
