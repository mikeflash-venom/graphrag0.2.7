# 在本机（运行 Web 服务的那台机）以【管理员身份】运行此脚本
# 用途：放行 8080 端口入站，并检查本机监听状态

$port = 8080
$ruleName = "GraphRAG-Web-8080"

Write-Host "=== 1. 检查端口 $port 是否在监听 ===" -ForegroundColor Cyan
$listening = netstat -an | findstr ":$port "
if ($listening) {
    Write-Host "OK: 端口 $port 已在监听" -ForegroundColor Green
    Write-Host $listening
} else {
    Write-Host "提示: 端口 $port 未监听，请先启动: uv run python ./web_interface/app.py" -ForegroundColor Yellow
}

Write-Host "`n=== 2. 删除旧规则（若存在）===" -ForegroundColor Cyan
Get-NetFirewallRule -DisplayName $ruleName -ErrorAction SilentlyContinue | Remove-NetFirewallRule -ErrorAction SilentlyContinue
Write-Host "已清理旧规则"

Write-Host "`n=== 3. 新建入站规则（域/专用/公用 全部放行）===" -ForegroundColor Cyan
try {
    New-NetFirewallRule -DisplayName $ruleName `
        -Direction Inbound `
        -Protocol TCP `
        -LocalPort $port `
        -Action Allow `
        -Profile Any `
        -ErrorAction Stop
    Write-Host "OK: 防火墙规则已添加，端口 $port 已放行" -ForegroundColor Green
} catch {
    Write-Host "错误: $_" -ForegroundColor Red
    Write-Host "请确认已用【管理员身份】运行 PowerShell" -ForegroundColor Yellow
    exit 1
}

Write-Host "`n=== 4. 本机 IP（供其他电脑访问用）===" -ForegroundColor Cyan
Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.IPAddress -notlike "127.*" } | ForEach-Object {
    Write-Host "  $($_.IPAddress)  ($($_.InterfaceAlias))"
}

Write-Host "`n其他电脑请在浏览器打开: http://192.168.56.87:8080" -ForegroundColor Green
Write-Host "若仍打不开，在【另一台电脑】上运行: Test-NetConnection -ComputerName 192.168.56.87 -Port 8080" -ForegroundColor Gray
