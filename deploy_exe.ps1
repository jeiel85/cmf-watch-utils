# 빌드된 exe 를 설치 위치에 배치하고 바탕화면 바로가기를 만든다.
#
# exe 는 한글 경로 밖(C:\Users\Public\CMFWatch)에 둔다 — 탐색기가 한글 경로의
# 아이콘 리소스를 못 읽어 바로가기가 빈 문서로 보이는 문제를 피하기 위함.
# 실행:  powershell -ExecutionPolicy Bypass -File deploy_exe.ps1
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot

$srcDir = Join-Path $PSScriptRoot 'dist\CMFDial'
$srcExe = Join-Path $srcDir 'CMFDial.exe'
if (-not (Test-Path $srcExe)) { throw "먼저 build_exe.ps1 로 빌드하세요: $srcExe 없음" }

$dst = 'C:\Users\Public\CMFWatch'
New-Item -ItemType Directory -Force -Path $dst | Out-Null
# 예전 이름(CMFWatchInstaller) 잔재 정리 후 새 이름으로 배치.
Remove-Item (Join-Path $dst 'CMFWatchInstaller.exe') -Force -ErrorAction SilentlyContinue
Copy-Item (Join-Path $srcDir '*') -Destination $dst -Recurse -Force
$exe = Join-Path $dst 'CMFDial.exe'

# 예전 이름의 바로가기 제거. 한글 리터럴은 Windows PowerShell 인코딩에서 깨질 수 있어,
# 'CMF Dial.lnk' 를 제외한 'CMF*.lnk' 를 지우는 ASCII 전용 방식을 쓴다.
$desktop = [Environment]::GetFolderPath('Desktop')
Get-ChildItem $desktop -Filter 'CMF*.lnk' -ErrorAction SilentlyContinue |
  Where-Object { $_.Name -ne 'CMF Dial.lnk' } | Remove-Item -Force -ErrorAction SilentlyContinue

$apps = Join-Path $desktop 'Apps'
New-Item -ItemType Directory -Force -Path $apps | Out-Null
$lnk = Join-Path $apps 'CMF Dial.lnk'
$ws = New-Object -ComObject WScript.Shell
$sc = $ws.CreateShortcut($lnk)
$sc.TargetPath = $exe
$sc.WorkingDirectory = $dst
$sc.IconLocation = "$exe,0"
$sc.Description = 'CMF Dial'
$sc.Save()

Write-Host "배치: $exe"
Write-Host "바로가기: $lnk"
