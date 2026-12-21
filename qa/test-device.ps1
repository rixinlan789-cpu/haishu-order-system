$ErrorActionPreference='Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)
$py=(Resolve-Path .venv/Scripts/python.exe).Path
$env:TEMP=(Resolve-Path private/temp).Path
$env:TMP=$env:TEMP
$env:PYTHONUTF8='1'
$env:HAISHU_DATA=(Resolve-Path private/browserdata).Path
$env:PORT='8879'
if($env:PGHOST -or $env:HAISHU_LIVE -eq '1'){throw 'QA requires isolated SQLite'}
if(Get-NetTCPConnection -LocalPort 8877 -State Listen -ErrorAction SilentlyContinue){throw 'QA busy'}
if(Get-NetTCPConnection -LocalPort 8879 -State Listen -ErrorAction SilentlyContinue){throw 'QA port in use'}
if($env:HAISHU_DATA -ne (Join-Path (Get-Location) 'private\browserdata')){throw 'Invalid QA database'}
& $py manage.py migrate --noinput
if($LASTEXITCODE){throw 'Migration failed'}
& $py manage.py flush --noinput
& $py manage.py initlocal
if($LASTEXITCODE){throw 'Seed failed'}
$p=Start-Process -FilePath $py -ArgumentList 'server.py' -WorkingDirectory (Get-Location).Path -WindowStyle Hidden -PassThru -RedirectStandardError (Join-Path (Get-Location) 'qa/device.log')
try{
 Start-Sleep -Seconds 2
 & node qa/device.cjs
 if($LASTEXITCODE){throw 'Browser test failed'}
}finally{
 $children=Get-CimInstance Win32_Process -Filter "ParentProcessId=$($p.Id)" | Where-Object {$_.CommandLine -like '*server.py*'}
 foreach($child in $children){Stop-Process -Id $child.ProcessId -ErrorAction SilentlyContinue}
 if(!$p.HasExited){$p.Kill()}
}
