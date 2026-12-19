$env:ASTUDIO_ACODE_HOME="$env:LOCALAPPDATA\Programs\AStudio Data\runtime\acode-home"
& "$env:LOCALAPPDATA\Programs\AStudio\resources\bin\acode-windows-x64.exe" mcp list
$chat="$env:LOCALAPPDATA\Programs\AStudio Data\acode-home-overlay\config.toml"
if(Test-Path -LiteralPath $chat){ Select-String -LiteralPath $chat -Pattern 'hackflows-finance' }
