# 一键上传：把本地 OpenDisplay-OM6626B 的改动提交并推送到 GitHub。
#
# 唯一目标仓库（2026-12-12 起）：
#   https://github.com/trz0332/OpenDisplay-OM6626B-ZKCxxx
# 两块板（2.13" 的 targets/om6626 与 4.2" 的 targets/om6626_42）都在同一个仓库里。
#
# 用法（一般由同目录的 upload.cmd 双击调用）：
#   powershell -NoProfile -ExecutionPolicy Bypass -File upload_repo.ps1
#   powershell -NoProfile -ExecutionPolicy Bypass -File upload_repo.ps1 -DryRun
#
# 认证：脚本不保存任何 token。HTTPS 推送由 Windows 凭据管理器里的
# GitHub 凭据（用户名 + Personal Access Token）完成，没有就会弹窗要求输入。
# 提示 "Authentication failed" 时：用的是 PAT（不是账号密码），且要有 repo 权限。

param(
    [string]$RepoPath = "",
    [string]$Remote = "origin",
    [string]$Url = "https://github.com/trz0332/OpenDisplay-OM6626B-ZKCxxx.git",
    [string]$Branch = "main",
    [switch]$DryRun
)

$ErrorActionPreference = "Continue"
if (-not $RepoPath) { $RepoPath = $PSScriptRoot }

function Say($text, $color = "Gray") { Write-Host $text -ForegroundColor $color }

Say ""
Say "============================================================" Cyan
Say "  Upload to GitHub" Cyan
Say ("  {0}" -f $Url) Cyan
Say "============================================================" Cyan
Say ""

if (-not (Test-Path (Join-Path $RepoPath ".git"))) {
    Say "找不到 git 仓库：$RepoPath" Red
    exit 2
}
Set-Location $RepoPath

# 1) remote 必须指向唯一目标仓库
$existing = (& git remote get-url $Remote 2>$null | Out-String).Trim()
if (-not $existing) {
    Say "添加 remote $Remote -> $Url"
    & git remote add $Remote $Url
} elseif ($existing -ne $Url) {
    Say "修正 remote $Remote：$existing -> $Url"
    & git remote set-url $Remote $Url
}

# 2) 分支
$cur = (& git rev-parse --abbrev-ref HEAD | Out-String).Trim()
if (-not $cur) { Say "取不到当前分支" Red; exit 1 }
if ($cur -ne $Branch) { Say "当前在 $cur，将推送到 $Branch 分支" Yellow }
Say "分支：$cur"

# 3) 暂存 + 提交（没改动就不提交）
& git add -A
$changes = (& git status --porcelain | Out-String).Trim()
if ($changes) {
    $count = ($changes -split "`n").Count
    Say "发现 $count 处改动，提交中…"
    if (-not $DryRun) {
        & git commit -q -m ("Update {0}" -f (Get-Date -Format "yyyy-MM-dd HH:mm"))
        if ($LASTEXITCODE -ne 0) { Say "提交失败（检查 user.name / user.email）" Red; exit 1 }
    }
} else {
    Say "工作区干净，无需提交"
}

# 4) 推送
if ($DryRun) {
    Say "DryRun：以下是要推送的内容（不真正推送）"
    & git push --dry-run -u $Remote $cur
    exit $LASTEXITCODE
}

Say "推送中…"
& git push -u $Remote $cur
$rc = $LASTEXITCODE

Say ""
if ($rc -eq 0) {
    $head = (& git log -1 --format="%h %s" | Out-String).Trim()
    Say "============================================================" Green
    Say "  UPLOAD OK" Green
    Say ("  {0}" -f $head) Green
    Say ("  {0}" -f $Url) Green
    Say "============================================================" Green
} else {
    Say "============================================================" Red
    Say "  UPLOAD FAILED" Red
    Say "  1) 认证失败：用 PAT（Personal Access Token），不是账号密码" Red
    Say "  2) 仓库不存在或没权限：确认 $Url 能打开" Red
    Say "  3) 网络问题：先试试能打开 https://github.com" Red
    Say "============================================================" Red
}
Say ""
exit $rc
