# 빌드된 exe 를 설치 위치에 배치하고 바탕화면 바로가기를 만든다.
#
# exe 는 한글 경로 밖(C:\Users\Public\CMFWatch)에 둔다 — 탐색기가 한글 경로의
# 아이콘 리소스를 못 읽어 바로가기가 빈 문서로 보이는 문제를 피하기 위함.
# 실행:  powershell -ExecutionPolicy Bypass -File deploy_exe.ps1
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot

$srcDir = Join-Path $PSScriptRoot 'dist\CMFWatchInstaller'
$srcExe = Join-Path $srcDir 'CMFWatchInstaller.exe'
if (-not (Test-Path $srcExe)) { throw "먼저 build_exe.ps1 로 빌드하세요: $srcExe 없음" }

$dst = 'C:\Users\Public\CMFWatch'
New-Item -ItemType Directory -Force -Path $dst | Out-Null
# onedir 전체(exe + _internal) 복사. 이전 onefile exe 잔재는 덮어써진다.
Copy-Item (Join-Path $srcDir '*') -Destination $dst -Recurse -Force
$exe = Join-Path $dst 'CMFWatchInstaller.exe'

$lnk = Join-Path ([Environment]::GetFolderPath('Desktop')) 'CMF 워치페이스 설치기.lnk'
$ws = New-Object -ComObject WScript.Shell
$sc = $ws.CreateShortcut($lnk)
$sc.TargetPath = $exe
$sc.WorkingDirectory = $dst
$sc.IconLocation = "$exe,0"
$sc.Description = 'CMF 워치페이스 설치기'
$sc.Save()

Write-Host "배치: $exe"
Write-Host "바로가기: $lnk"
