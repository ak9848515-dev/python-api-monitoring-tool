param([ValidateRange(1,1440)][int]$IntervalMinutes = 5)

$ErrorActionPreference = "Stop"

$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$Python = (Get-Command python -ErrorAction Stop).Source
$TaskName = "PythonApiMonitor"

$Action = New-ScheduledTaskAction `
    -Execute $Python `
    -Argument "-m api_monitor.checker" `
    -WorkingDirectory $ProjectRoot

$StartTime = (Get-Date).AddMinutes(1)

$Trigger = New-ScheduledTaskTrigger `
    -Once `
    -At $StartTime `
    -RepetitionInterval (New-TimeSpan -Minutes $IntervalMinutes) `
    -RepetitionDuration (New-TimeSpan -Days 3650)

$Principal = New-ScheduledTaskPrincipal `
    -UserId "$env:USERDOMAIN\$env:USERNAME" `
    -LogonType Interactive `
    -RunLevel Limited

$Settings = New-ScheduledTaskSettingsSet `
    -StartWhenAvailable `
    -MultipleInstances IgnoreNew

Register-ScheduledTask `
    -TaskName $TaskName `
    -Action $Action `
    -Trigger $Trigger `
    -Principal $Principal `
    -Settings $Settings `
    -Description "Runs the local Python API monitor every $IntervalMinutes minutes." `
    -Force | Out-Null

Write-Host "Scheduled task registered successfully." -ForegroundColor Green
Write-Host "Interval: $IntervalMinutes minutes"
Write-Host "Project: $ProjectRoot"
