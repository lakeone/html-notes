param(
    [switch]$Push,
    [switch]$Serve,
    [string]$Message = "Add/update HTML notes",
    [int]$Port = 8080
)

$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot

python scripts/build_index.py

if ($Push) {
    git add -A
    $status = git status --porcelain
    if (-not $status) {
        Write-Host "No changes to commit."
    } else {
        git commit -m $Message
        git push
    }
}

if ($Serve) {
    Write-Host "Starting local preview at http://localhost:$Port/ (Ctrl+C to stop)"
    python -m http.server $Port
}
