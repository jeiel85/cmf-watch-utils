# CMF Dial — 실행파일(.exe) 빌드
#
# onedir(폴더형) 로 빌드한다. onefile 은 실행할 때마다 임시폴더에 압축을 풀어 첫 화면이
# 느리다 — onedir 은 압축 해제가 없어 바로 뜬다. 바로가기는 폴더 안 exe 를 가리킨다.
#
# 결과: dist\CMFDial\CMFDial.exe  (+ _internal\)
# 실행:  powershell -ExecutionPolicy Bypass -File build_exe.ps1
# 검증:  dist\CMFDial\CMFDial.exe --selftest   (종료코드 0 이면 정상)
#        워치 검색 없이 점검하려면 --selftest --no-scan
#
# 설치 배치·바로가기는 deploy_exe.ps1 참고.
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$env:PYTHONUTF8 = '1'

function Invoke-Uv {
  if (Get-Command uv -ErrorAction SilentlyContinue) { uv @args } else { python -m uv @args }
}

Invoke-Uv run pyinstaller --noconfirm --onedir --windowed `
  --name CMFDial `
  --icon assets/icon.ico `
  --add-data "assets/icon.png;assets" `
  --paths . `
  --collect-submodules gui `
  --collect-all sv_ttk --collect-all winrt --collect-all bleak `
  --collect-submodules cmf_watch_utils --collect-submodules fwkit `
  tools/install_gui.py
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed: exit code $LASTEXITCODE" }

Write-Host "`n완료: dist\CMFDial\CMFDial.exe"
