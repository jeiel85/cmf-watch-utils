# CMF 워치페이스 설치기 — 실행파일(.exe) 빌드
#
# onedir(폴더형) 로 빌드한다. onefile 은 실행할 때마다 임시폴더에 압축을 풀어 첫 화면이
# 느리다 — onedir 은 압축 해제가 없어 바로 뜬다. 바로가기는 폴더 안 exe 를 가리킨다.
#
# 결과: dist\CMFWatchInstaller\CMFWatchInstaller.exe  (+ _internal\)
# 실행:  powershell -ExecutionPolicy Bypass -File build_exe.ps1
# 검증:  dist\CMFWatchInstaller\CMFWatchInstaller.exe --selftest   (종료코드 0 이면 정상)
#
# 설치 배치·바로가기는 deploy_exe.ps1 참고.
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$env:PYTHONUTF8 = '1'

python -m uv run pyinstaller --noconfirm --onedir --windowed `
  --name CMFWatchInstaller `
  --icon assets/icon.ico `
  --add-data "assets/icon.png;assets" `
  --paths . `
  --collect-submodules gui `
  --collect-all sv_ttk --collect-all winrt --collect-all bleak `
  --collect-submodules cmf_watch_utils --collect-submodules fwkit `
  tools/install_gui.py

Write-Host "`n완료: dist\CMFWatchInstaller\CMFWatchInstaller.exe"
