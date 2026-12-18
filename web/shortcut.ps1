# Tworzy skrot "MULTImediaTOOL" na pulpicie (wywolywane z INSTALL.bat w paczce).
$root = Split-Path $PSScriptRoot -Parent
Get-ChildItem $root -Recurse -File | Unblock-File  # zdejmuje znacznik "pobrane z internetu", żeby Windows nie straszył przy starcie
$s = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path ([Environment]::GetFolderPath('Desktop')) 'MULTImediaTOOL.lnk'))
$py = Join-Path $root 'python\pythonw.exe'
if (-not (Test-Path $py)) { $py = Join-Path (Split-Path (Get-Command python).Source) 'pythonw.exe' }  # folder projektu: Python z systemu
$s.TargetPath = $py
$s.Arguments = '"' + (Join-Path $root 'web\app.py') + '" --app'
$s.WorkingDirectory = $root
$s.IconLocation = Join-Path $root 'web\static\icon.ico'
$s.Description = 'MULTImediaTOOL'
$s.Save()
