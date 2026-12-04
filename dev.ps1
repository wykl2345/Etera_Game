# Etera_Game Windows 原生一键启动脚本（后端 WS + 前端 Vite）
# 用法: .\dev.ps1        （Ctrl+C 停止全部，或运行 .\stop.ps1）
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path

$Python = if (Test-Path "$Root\.venv\Scripts\python.exe") {
    "$Root\.venv\Scripts\python.exe"
} else {
    "python"
}

Write-Host "════════════════════════════════════════"
Write-Host "  Etera_Game Windows 原生开发环境启动中"
Write-Host "  前端:  http://127.0.0.1:5173"
Write-Host "  后端:  ws://127.0.0.1:8765 (静态 :8766)"
Write-Host "  按 Ctrl+C 停止（或另开终端运行 .\stop.ps1）"
Write-Host "════════════════════════════════════════"

$backend = Start-Process -FilePath $Python -ArgumentList "main.py" -WorkingDirectory "$Root\backend" -NoNewWindow -PassThru
$frontend = Start-Process -FilePath "npm.cmd" -ArgumentList "run", "dev" -WorkingDirectory "$Root\frontend" -NoNewWindow -PassThru

try {
    Wait-Process -Id $backend.Id, $frontend.Id
} finally {
    foreach ($p in @($backend, $frontend)) {
        if ($p -and -not $p.HasExited) {
            Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
        }
    }
    Write-Host "已停止 Etera_Game 开发服务。"
}
