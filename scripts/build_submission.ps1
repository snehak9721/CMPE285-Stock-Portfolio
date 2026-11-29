param(
    [string]$Output = "CMPE285-Stock-Portfolio-Submission.zip"
)

$ErrorActionPreference = "Stop"
$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot ".."))
$OutputPath = Join-Path $ProjectRoot $Output
$StageRoot = Join-Path ([System.IO.Path]::GetTempPath()) "cmpe285-submission"
$StageProject = Join-Path $StageRoot "CMPE285-Stock-Portfolio"

if (Test-Path -LiteralPath $StageRoot) {
    Remove-Item -LiteralPath $StageRoot -Recurse -Force
}
New-Item -ItemType Directory -Path $StageProject | Out-Null

$include = @(
    "app.py",
    "market_data.py",
    "mock_backend.py",
    "conftest.py",
    "pytest.ini",
    "requirements.txt",
    "requirements-evidence.txt",
    "README.md",
    "STRATEGY_METHODOLOGY.md",
    "CMPE285-SETUP-QA.md",
    "GRADER_TEST_CASES.md",
    "test_mock_backend.py",
    "tests",
    "scripts"
)

foreach ($relativePath in $include) {
    $source = Join-Path $ProjectRoot $relativePath
    Copy-Item -LiteralPath $source -Destination $StageProject -Recurse -Force
}

$stagedScripts = Join-Path $StageProject "scripts"
Get-ChildItem -LiteralPath $stagedScripts -Filter "build_submission.ps1" -File |
    Remove-Item -Force

Get-ChildItem -LiteralPath $StageProject -Recurse -Force -Directory |
    Where-Object { $_.Name -in @("__pycache__", ".pytest_cache") } |
    Sort-Object FullName -Descending |
    Remove-Item -Recurse -Force
Get-ChildItem -LiteralPath $StageProject -Recurse -Force -File -Filter "*.pyc" |
    Remove-Item -Force

if (Test-Path -LiteralPath $OutputPath) {
    Remove-Item -LiteralPath $OutputPath -Force
}
Compress-Archive -LiteralPath $StageProject -DestinationPath $OutputPath -CompressionLevel Optimal
Remove-Item -LiteralPath $StageRoot -Recurse -Force

Write-Output "Created $OutputPath"
