param(
    [switch]$Push,
    [switch]$Serve,
    [string]$Message = "",
    [int]$Port = 8080
)

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
Set-Location -LiteralPath $PSScriptRoot

$ghDir = "C:\Program Files\GitHub CLI"
if ((Test-Path -LiteralPath $ghDir) -and ($env:PATH -notlike "*$ghDir*")) {
    $env:PATH = "$env:PATH;$ghDir"
}

Write-Host "[1/3] 正在扫描 notes/ 并重建目录索引..." -ForegroundColor Cyan
python scripts/build_index.py
if ($LASTEXITCODE -ne 0) {
    throw "生成索引失败（退出码 $LASTEXITCODE）"
}

if ($Push) {
    Write-Host "[2/3] 正在检查变更..." -ForegroundColor Cyan
    git add -A
    $status = git status --porcelain
    if (-not $status) {
        Write-Host "没有检测到新笔记或文件改动，无需上传。" -ForegroundColor Yellow
    } else {
        if ([string]::IsNullOrWhiteSpace($Message)) {
            $ts = Get-Date -Format "yyyy-MM-dd HH:mm"
            $Message = "Update notes ($ts)"
        }
        Write-Host "[3/3] 正在提交并推送到 GitHub..." -ForegroundColor Cyan
        git commit -m $Message
        if ($LASTEXITCODE -ne 0) {
            throw "git commit 失败（退出码 $LASTEXITCODE）"
        }
        git push
        if ($LASTEXITCODE -ne 0) {
            throw "git push 失败（退出码 $LASTEXITCODE）"
        }
        Write-Host ""
        Write-Host "上传成功！GitHub Actions 约 15 秒后自动更新线上站点：" -ForegroundColor Green
        Write-Host "https://lakeone.github.io/html-notes/" -ForegroundColor Green
    }
}

if ($Serve) {
    Write-Host "Starting local preview at http://localhost:$Port/ (Ctrl+C to stop)" -ForegroundColor Cyan
    python -m http.server $Port
}