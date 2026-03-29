$WshShell = New-Object -ComObject WScript.Shell
$Shortcut = $WshShell.CreateShortcut("$Home\Desktop\AutoMaster Pro.lnk")
$Shortcut.TargetPath = "$PSScriptRoot\run_gui.bat"
$Shortcut.WorkingDirectory = $PSScriptRoot
$Shortcut.IconLocation = "shell32.dll,43"
$Shortcut.Description = "AutoMaster Pro - Music Automation"
$Shortcut.Save()
Write-Host "Desktop shortcut created successfully!" -ForegroundColor Green
pause
