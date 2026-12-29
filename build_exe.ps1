# CMF 워치페이스 설치기 — 단독 실행파일(.exe) 빌드
#
# 결과: dist\CMFWatchInstaller.exe  (onefile, 콘솔 없는 GUI)
# 실행:  powershell -ExecutionPolicy Bypass -File build_exe.ps1
# 검증:  dist\CMFWatchInstaller.exe --selftest   (종료코드 0 이면 정상)
#
# 설치 배치·바로가기는 deploy_exe.ps1 참고.
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$env:PYTHONUTF8 = '1'

python -m uv run pyinstaller --noconfirm --onefile --windowed `
  --name CMFWatchInstaller `
  --icon assets/icon.ico `
  --add-data "assets/icon.png;assets" `
  --paths . `
  --collect-submodules gui `
  --collect-all sv_ttk --collect-all winrt --collect-all bleak `
  --collect-submodules cmf_watch_utils --collect-submodules fwkit `
  tools/install_gui.py

Write-Host "`n완료: dist\CMFWatchInstaller.exe"
