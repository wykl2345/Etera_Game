# 停止 Etera_Game Windows 开发服务（按端口精确识别：5173 / 8765 / 8766）
$ports = @(5173, 8765, 8766)
$killed = 0

Write-Host "═══ 停止 Etera_Game 开发服务 ═══"
foreach ($port in $ports) {
    $conns = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
    foreach ($c in $conns) {
        if ($c.OwningProcess -gt 0) {
            try {
                Stop-Process -Id $c.OwningProcess -Force -ErrorAction Stop
                Write-Host "[✓] 已结束监听端口 $port 的进程 (PID $($c.OwningProcess))"
                $killed++
            } catch {
                Write-Warning "无法结束 PID $($c.OwningProcess) (端口 $port): $_"
            }
        }
    }
}

if ($killed -eq 0) {
    Write-Host "[-] 没有发现运行中的服务（5173/8765/8766）"
}
