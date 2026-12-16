<#
.SYNOPSIS
    把 OpenDisplay-OM6626B 的本地改动提交并推送到你自己的 GitHub 仓库。

.DESCRIPTION
    做的事情（按顺序）：
      1. 切到仓库目录（默认 D:\Seafile\OM6626B\OpenDisplay-OM6626B）
      2. 检查 / 补上 git 的 user.name、user.email（只写本仓库的 --local 配置）
      3. 把 origin 指到 -RepoUrl；原来的上游（thelok1s/OpenDisplay-OM6626B）自动改名为 upstream
      4. git add -A 并打印改动摘要（.deps/build 等已被 .gitignore 排除）
      5. 提交（默认英文提交信息，可用 -Message 覆盖）
      6. 推送到 origin 的 -Branch（默认 main），并设置上游跟踪
      7. 失败时按原因给出下一步（认证失败 → PAT；仓库不存在 → 先去建）

    认证：本脚本不保存任何 token。HTTPS 推送时 git 会要求输入
    GitHub 用户名 + Personal Access Token（不是登录密码），
    成功后用 Windows 凭据管理器（wincred）记住。

.PARAMETER RepoUrl
    你的 GitHub 仓库地址，例如 https://github.com/yourname/OpenDisplay-OM6626B.git
    或 git@github.com:yourname/OpenDisplay-OM6626B.git

.PARAMETER Message
    提交信息；不传则用默认的这次移植汇总。

.PARAMETER Branch
    推送分支，默认 main。

.PARAMETER Name
    本仓库的 git user.name（没配时才用）。

.PARAMETER Email
    本仓库的 git user.email（没配时才用）。

.PARAMETER IncludeDocs
    把移植文档一起放进仓库的 docs/port/ 再提交
    （移植总结、刷机指南、移植说明；默认不带）。

.PARAMETER DryRun
    只打印将要执行的步骤，不修改仓库、不提交、不推送。

.EXAMPLE
    .\upload_github.ps1 -DryRun

.EXAMPLE
    .\upload_github.ps1 -RepoUrl https://github.com/yourname/OpenDisplay-OM6626B.git

.EXAMPLE
    .\upload_github.ps1 -RepoUrl git@github.com:yourname/OpenDisplay-OM6626B.git `
        -Name "Your Name" -Email "you@example.com" -IncludeDocs
#>
[CmdletBinding()]
param(
    [string]$RepoUrl,
    [string]$Message,
    [string]$Branch = "main",
    [string]$Name,
    [string]$Email,
    [switch]$IncludeDocs,
    [switch]$DryRun,
    [string]$RepoPath = ""
)

# 注意：这里用 Continue。git 在“查询类”命令上（remote get-url / log / config）
# 未命中时会写 stderr，用 Stop 会被当成致命错误中断。
$ErrorActionPreference = "Continue"
if (-not $RepoPath) { $RepoPath = $PSScriptRoot }
$UpstreamUrl = "https://github.com/thelok1s/OpenDisplay-OM6626B.git"

function Say($text) { Write-Host $text }
function Step($text) { Write-Host ""; Write-Host "== $text" -ForegroundColor Cyan }
function Ok($text)   { Write-Host "   OK  $text" -ForegroundColor Green }
function Warn($text) { Write-Host "   !   $text" -ForegroundColor Yellow }
function Die($text)  { Write-Host ""; Write-Host "错误：$text" -ForegroundColor Red; exit 1 }

# ---------------- 1. 仓库 ----------------
Step "仓库"
if (-not (Test-Path (Join-Path $RepoPath ".git"))) { Die "找不到 git 仓库：$RepoPath" }
Push-Location $RepoPath
try {
    $top = (& git rev-parse --show-toplevel 2>$null | Out-String).Trim()
    if ($LASTEXITCODE -ne 0 -or -not $top) { Die "$RepoPath 不是 git 仓库" }
    $currentBranch = (& git branch --show-current | Out-String).Trim()
    Ok ((Split-Path $top -Leaf) + "  （分支 " + $currentBranch + "）")

    # ---------------- 2. 身份 ----------------
    Step "提交身份"
    $cfgName = (& git config --local user.name 2>$null | Out-String).Trim()
    $cfgMail = (& git config --local user.email 2>$null | Out-String).Trim()
    if (-not $cfgName -and -not $Name) {
        if ($DryRun) { $Name = "<未配置，运行时会提示>" }
        else { $Name = (Read-Host "    git user.name（例如你的 GitHub 用户名）").Trim() }
    }
    if (-not $cfgMail -and -not $Email) {
        if ($DryRun) { $Email = "<未配置，运行时会提示>" }
        else { $Email = (Read-Host "    git user.email（例如 you@example.com）").Trim() }
    }
    if (-not $DryRun) {
        if (-not $cfgName) { if (-not $Name) { Die "缺少 git user.name" }; & git config --local user.name $Name | Out-Null; $cfgName = $Name }
        if (-not $cfgMail) { if (-not $Email) { Die "缺少 git user.email" }; & git config --local user.email $Email | Out-Null; $cfgMail = $Email }
        Ok "$cfgName <$cfgMail>"
    } else {
        Ok "name=$cfgName  email=$cfgMail"
    }

    # ---------------- 3. remote ----------------
    Step "remote"
    $originUrl = (& git remote get-url origin 2>$null | Out-String).Trim()
    if (-not $RepoUrl) {
        if ($originUrl -and $originUrl -ne $UpstreamUrl) {
            $RepoUrl = $originUrl
            Ok "沿用现有 origin：$RepoUrl"
        } else {
            Say ""
            Say "    origin 现在还指着上游仓库：$UpstreamUrl"
            Say "    请用 -RepoUrl 指定你自己的仓库，例如："
            Say "      .\upload_github.ps1 -RepoUrl https://github.com/你的用户名/OpenDisplay-OM6626B.git"
            Die "缺少 -RepoUrl"
        }
    }
    $existingUpstream = (& git remote get-url upstream 2>$null | Out-String).Trim()
    if ($originUrl -eq $UpstreamUrl -and -not $existingUpstream) {
        if ($DryRun) {
            Ok "会把 origin 改名为 upstream（保留上游，方便以后合并）"
        } else {
            & git remote rename origin upstream | Out-Null
            if ($LASTEXITCODE -ne 0) { Die "改 origin 名字失败" }
            Ok "origin → upstream（保留上游）"
        }
    }
    if ($DryRun) {
        Ok "origin 将指向：$RepoUrl"
    } else {
        $current = (& git remote get-url origin 2>$null | Out-String).Trim()
        if ($current) {
            if ($current -ne $RepoUrl) { & git remote set-url origin $RepoUrl | Out-Null }
        } else {
            & git remote add origin $RepoUrl | Out-Null
        }
        if ($LASTEXITCODE -ne 0) { Die "设置 origin 失败" }
        Ok "origin = $RepoUrl"
        $helper = (& git config --get credential.helper 2>$null | Out-String).Trim()
        if (-not $helper) {
            & git config --local credential.helper wincred | Out-Null
            Ok "已设置 credential.helper=wincred（首次推送会询问用户名 + PAT，之后记住）"
        }
    }

    # ---------------- 4. 暂存 ----------------
    Step "暂存改动"
    if ($IncludeDocs) {
        $docs = @(
            "ZKC21B_移植总结.md",
            "OpenDisplay-OM6626B_刷机指南.md",
            "ZKC21B_移植说明.md"
        )
        $dest = Join-Path $RepoPath "docs\port"
        $workspace = Split-Path $RepoPath -Parent
        if ($DryRun) {
            Ok "会把移植文档复制到 docs\port\ 并提交"
        } else {
            New-Item -ItemType Directory -Force -Path $dest | Out-Null
            foreach ($doc in $docs) {
                $src = Join-Path $RepoPath $doc
                if (-not (Test-Path $src)) { $src = Join-Path $workspace $doc }
                if (Test-Path $src) { Copy-Item $src $dest -Force; Ok "复制 $doc → docs\port\" }
                else { Warn "没有找到 $doc（跳过）" }
            }
        }
    }
    if (-not $DryRun) { & git add -A | Out-Null }
    $status = (& git status --short | Out-String).Trim()
    if ($status) {
        Say ""
        $status -split "`r?`n" | ForEach-Object { Say "    $_" }
        $stat = (& git diff --cached --stat | Out-String).Trim()
        if ($stat) { Say ""; $stat -split "`r?`n" | ForEach-Object { Say "    $_" } }
    } else {
        Ok "没有未提交的改动"
    }

    # ---------------- 5. 提交 ----------------
    Step "提交"
    if (-not $Message) {
        $Message = "ZKC21B-NAE4 port: calendar page, photo persistence in flash, deep-sleep idle + adaptive advertising (fast 120s then 5s)"
    }
    $staged = (& git diff --cached --name-only | Out-String).Trim()
    if ($DryRun) {
        $would = (& git status --porcelain | Out-String).Trim()
        $count = 0
        if ($would) { $count = ($would -split "`r?`n").Count }
        if ($count -gt 0) {
            Ok "将提交 $count 个文件"
            Ok "提交信息：$Message"
        } else {
            Ok "没有需要提交的内容"
        }
    } elseif (-not $staged) {
        Ok "没有需要提交的内容"
    } else {
        & git commit -m $Message | Out-Null
        if ($LASTEXITCODE -ne 0) { Die "git commit 失败（见上面的输出）" }
        $short = (& git rev-parse --short HEAD | Out-String).Trim()
        Ok "已提交 $short"
        Ok $Message
    }

    # ---------------- 6. 推送 ----------------
    Step "推送"
    if ($DryRun) {
        Say "    将执行：git push -u origin $Branch"
        $pending = (& git log "origin/$Branch..HEAD" --oneline 2>$null | Out-String).Trim()
        if ($pending) { Say "    待推送的提交："; $pending -split "`r?`n" | ForEach-Object { Say "      $_" } }
        Say ""
        Say "  DryRun：没有修改仓库、没有提交、没有推送。"
        exit 0
    }

    # git 把进度/结果写到 stderr；Windows PowerShell 5.1 会把它包成
    # NativeCommandError 渲染一堆红字。用 cmd /c 合并 stderr，拿到的就是纯文本。
    $pushOut = (cmd /c "git push -u origin $Branch 2>&1" | Out-String)
    $pushRc = $LASTEXITCODE
    if ($null -eq $pushOut) { $pushOut = "" }
    Say ""
    $pushOut.TrimEnd() -split "`r?`n" | ForEach-Object { if ($_ -ne "") { Say "    $_" } }
    if ($pushRc -ne 0) {
        Say ""
        if ($pushOut -match "Authentication failed|could not read Username|terminal prompts disabled|403") {
            Warn "认证失败。GitHub 不接受登录密码，需要 Personal Access Token："
            Say  "      1) 打开 https://github.com/settings/tokens → Generate new token (classic)"
            Say  "         勾选 repo 权限，生成后复制（只显示一次）"
            Say  "      2) 重新运行本脚本，用户名填 GitHub 用户名，密码处粘贴 token"
            Say  "      3) 想用 SSH 的话：把 -RepoUrl 换成 git@github.com:你的用户名/OpenDisplay-OM6626B.git"
        } elseif ($pushOut -match "Repository not found|does not appear to be a git repository|404") {
            Warn "远端仓库不存在或地址不对：$RepoUrl"
            Say  "      先在 https://github.com/new 建一个空仓库（不要勾 README/.gitignore），再重跑本脚本。"
        } elseif ($pushOut -match "rejected|non-fast-forward|fetch first") {
            Warn "远端已有本脚本之外的提交，先合并再推："
            Say  "      git pull --rebase origin $Branch"
            Say  "      .\upload_github.ps1 -RepoUrl $RepoUrl"
        } else {
            Warn "推送失败，把上面的输出发我。"
        }
        exit 1
    }

    $web = $RepoUrl -replace "\.git$", "" -replace "^git@github\.com:", "https://github.com/"
    Say ""
    Say "============================================================"
    Say "  上传成功：$web"
    Say "  分支：$Branch"
    Say "============================================================"
    exit 0
}
finally {
    Pop-Location
}
