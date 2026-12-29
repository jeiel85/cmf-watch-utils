# CMF Watch Pro 2 편의 래퍼
# 사용 예:
#   .\handoff\cmf.ps1 scan
#   .\handoff\cmf.ps1 pair
#   .\handoff\cmf.ps1 dials
#   .\handoff\cmf.ps1 install faces\meridian.bin        # 빈 칸(append)
#   .\handoff\cmf.ps1 install faces\meridian.bin 368     # dial id 368 덮어쓰기
#   .\handoff\cmf.ps1 delete 368
#   .\handoff\cmf.ps1 gui                                # 설치 GUI 창 열기
param(
  [Parameter(Position=0)][string]$cmd,
  [Parameter(Position=1)]$a,
  [Parameter(Position=2)]$b
)
$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8'
Set-Location (Split-Path $PSScriptRoot -Parent)   # 저장소 루트
$py = @('-m', 'uv', 'run', 'python', 'tools/cmf_watch.py')

switch ($cmd) {
  'gui'     { python -m uv run python tools/install_gui.py }
  'scan'    { python @py scan }
  'pair'    { python @py pair }
  'dials'   { python @py wf-dials }
  'install' {
    if (-not $a) { Write-Host 'install <bin> [old-id]  — .bin 파일을 지정하세요'; break }
    $old = if ($b) { "$b" } else { '0' }
    python @py wf-flash --file $a --old-id $old
  }
  'delete'  {
    if (-not $a) { Write-Host 'delete <id>  — wf-dials의 dial id를 지정하세요'; break }
    python @py wf-delete --old-id $a
  }
  default   { Write-Host 'usage: cmf.ps1 gui | scan | pair | dials | install <bin> [old-id] | delete <id>' }
}
