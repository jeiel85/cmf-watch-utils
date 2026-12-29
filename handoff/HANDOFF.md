# CMF Watch Pro 2 — 터치 없이 워치페이스 다루기 (핸드오프)

작성일: 2026-12-29 · 대상 기기: CMF Watch Pro 2 (모델 D398, 펌웨어 1.0.0.73), 터치 완전 먹통

## 요약 — 지금까지 된 것

터치가 완전히 죽은 워치에 **화면을 한 번도 안 건드리고** PC에서 블루투스로 커스텀 워치페이스 설치에 성공했다.

- **원리**: 워치가 BLE 셸 명령 `AT GETSECRET`에 인증 비밀키를 그냥 내준다 → 워치 탭 확인 없이 암호 계산(키 유도 → 세션 키)만으로 인증 성립 → 페이스 전송·설치.
- **검증**: 테스트 페이스(Meridian)를 마지막 슬롯에 설치, 워치 화면에 표시되는 것까지 확인.
- 즉, **터치 고장은 워치페이스 자작/설치에 걸림돌이 아니다.** (단, 워치에서 직접 페이스를 "넘겨" 고르는 조작은 터치가 필요 → 아래 "다음 할 일 3" 참고)

## 환경 — 꼭 기억할 함정

- 도구: `fmctools/cmf-watch-utils` (이 저장소). Python + uv.
- **경로를 짧게 둘 것**: Windows 260자(MAX_PATH) 제한 때문에 깊은 경로(`...\scratch-workspaces\...`)에선 BLE용 DLL 로드가 실패한다(에러: `파일 이름이나 확장명이 너무 깁니다`). `C:\Users\<이름>\cmf-watch` 처럼 짧은 경로에 둔다.
- **한글 콘솔 인코딩**: 스캔 출력에 특수문자가 든 기기명이 있으면 cp949 에러가 난다. 실행 전 `$env:PYTHONUTF8='1'` (아래 `cmf.ps1`이 자동 처리).
- 설치: `python -m uv sync --no-dev` — uv가 Python 3.12와 bleak 등을 알아서 받는다. (이 PC의 기본 Python은 3.14지만 uv가 3.12를 따로 쓴다.)
- 블루투스: BLE 어댑터 필요. 이 작업은 USB BLE 동글(TP-Link)로 확인됨.

## 집에서 이어서 — 셋업

```powershell
gh repo clone jeiel85/cmf-watch-utils C:\Users\<이름>\cmf-watch
cd C:\Users\<이름>\cmf-watch
python -m uv sync --no-dev
```

- LFS에 펌웨어 덤프(수십 MB)가 있다. 안 받으려면 클론 전에 `$env:GIT_LFS_SKIP_SMUDGE='1'`. 워치페이스 설치만 할 거면 펌웨어는 필요 없다.
- 워치 준비: 폰에서 **Nothing X를 닫는다**(삭제·"기기 연결 해제"가 아니라 그냥 앱 닫기/폰 블루투스 OFF) → 크라운 버튼으로 워치를 깨운다 → PC 옆에 둔다. (워치는 한 번에 앱 하나만 붙으므로 Nothing X를 놔야 PC가 붙는다.)

## 연결·설치 명령 (핵심)

편의 스크립트 `handoff/cmf.ps1`을 쓰거나, 아래 원본 명령을 직접 쓴다. 모두 저장소 루트에서 실행.

```powershell
# 0) (매번) 인코딩
$env:PYTHONUTF8='1'

# 1) 스캔 — 목록에 'CMF Watch Pro 2-xxxx'가 떠야 함
python -m uv run python tools/cmf_watch.py scan

# 2) 인증 — 최초 1회. 상태가 tools/.watch_state.json 에 저장됨(비밀키 포함 → 절대 커밋 금지, .gitignore로 제외됨)
python -m uv run python tools/cmf_watch.py pair

# 3) 설치된 페이스 목록·슬롯 확인
python -m uv run python tools/cmf_watch.py wf-dials

# 4a) 빈 칸에 설치
python -m uv run python tools/cmf_watch.py wf-flash --file faces/<이름>.bin --old-id 0

# 4b) 슬롯이 꽉 찼을 때(기본 6개가 보통 꽉 참) — 덮어쓸 dial id 지정(wf-dials에 뜨는 id, 예: 368)
python -m uv run python tools/cmf_watch.py wf-flash --file faces/<이름>.bin --old-id 368

# 5) 삭제
python -m uv run python tools/cmf_watch.py wf-delete --old-id <id>
```

주의:
- 설치 후 그 페이스가 현재 표시 페이스로 활성화된다(wf-dials 헤더의 활성 인덱스가 바뀜).
- 작업 끝나면 **폰 블루투스를 다시 켜면** Nothing X가 저장된 키로 알아서 재연결된다.
- 덮어써서 지운 기본 페이스는 나중에 **Nothing X 워치페이스 갤러리**에서 다시 받으면 복구된다.
- 이 저장소는 **공개 포크**다. 비밀키(`.watch_state.json`)·워치 BLE 주소(MAC) 같은 건 커밋하지 않는다.
- **커스텀 펌웨어 플래시는 하지 말 것.** 워치페이스는 펌웨어를 안 건드려 안전하지만, 펌웨어 교체는 벽돌 위험이 있고 물리 복구가 미검증이다.

## 다음 할 일

### 1. 내 전용 페이스 디자인 (바로 가능)
- [FMC 편집기](https://fmc.tools/editor)에서 디자인 → `.bin` 내보내기 → 위 `wf-flash`로 설치.
- 기성 페이스는 [FMC 스토어](https://fmc.tools)에서 `.bin` 다운로드.

### 2. 설치 GUI 폼 (완성됨 — MVC + 모던 테마 + 미리보기)
- 스캔→워치 선택→설치된 페이스·슬롯→`.bin` 선택→[빈 칸에 설치]/[선택 슬롯 덮어쓰기]/[선택 슬롯 삭제]. 진행률·로그·**.bin 미리보기** 포함.
- 실행: `python -m uv run python tools/install_gui.py`  (또는 `handoff\cmf.ps1 gui`)
- 자가점검(워치 없이 구성만): `python -m uv run python tools/install_gui.py --selftest`
- **구조(MVC)**: `tools/install_gui.py`는 런처일 뿐이고 실제 구현은 `gui/` 패키지.
  - `gui/model.py` — BLE(기존 `cmf_watch_utils` 재사용) + 워치페이스 디코딩/미리보기(`fwkit.wfdl`). Tk 없음.
  - `gui/view.py` — 위젯·스타일만. BLE 없음.
  - `gui/controller.py` — 이벤트↔모델 연결 + 워커 스레드 asyncio 루프 + 큐(스레드 안전).
  - `gui/theme.py` — 디자인 토큰 + 테마 적용.  `gui/app.py` — 조립·실행.
- **디자인**: `getdesign.md`가 디자인 시스템(색·타이포·간격·컴포넌트)의 기준. 테마 프레임워크는 **sv-ttk**(다크, Win11 Fluent) — `pyproject.toml`에 의존성으로 추가됨(`uv sync`로 자동 설치). 없으면 기본 ttk로 폴백.
- **미리보기 원리**: `.bin`의 전체화면 리소스 중 첫 불투명 레이어를 메인으로 렌더, 그 뒤 불투명 전체화면(=AOD)은 제외. `gui/model.render_preview()`.
- 삭제는 전송 채움용으로 아무 `.bin`이나 선택해 두어야 동작(프로토콜 특성).
- **설치된 페이스 미리보기**: 워치는 설치된 face 원본을 되돌려주지 않는다(다운로드 명령 없음). 그래서 이 앱으로 설치할 때 dial id 로 썸네일을 `%LOCALAPPDATA%\CMFWatch\thumbs\<id>.png` 에 캐시해 두고, 슬롯 선택 시 보여준다. 기본 내장 face 는 원본이 없어 "원본 없음".
- 참고: **디자인용** 편집기는 [FMC 편집기](https://fmc.tools/editor). 이 GUI는 "**설치·관리**" 전용.

### 2-1. 실행파일(.exe) · 바탕화면 바로가기
파이썬·uv 없이 더블클릭으로 쓰도록 PyInstaller 로 빌드한다. **onedir(폴더형)** 로 만든다 —
onefile 은 실행할 때마다 ~24MB 를 임시폴더에 풀어 첫 화면이 느리다. onedir 은 압축 해제가 없어 바로 뜬다.
- 빌드:  `powershell -ExecutionPolicy Bypass -File build_exe.ps1` → `dist\CMFWatchInstaller\CMFWatchInstaller.exe` (+ `_internal\`), 콘솔 없음.
- 검증:  `dist\CMFWatchInstaller\CMFWatchInstaller.exe --selftest` (종료코드 0 = 모든 의존성 번들 + 워커 스레드 BLE 정상).
- 배치·바로가기:  `powershell -ExecutionPolicy Bypass -File deploy_exe.ps1` → `C:\Users\Public\CMFWatch\` 에 폴더 통째 복사 + `바탕화면\Apps` 에 `CMF Dial` 바로가기.
- **빠른 첫 화면**: onedir + `gui/app.py` 에서 창을 먼저 그린 뒤(`root.after`) bleak/winrt 를 지연 로드. 무거운 BLE import 전에 창이 보인다.
- **왜 Public 폴더?** 한글 사용자 경로(`C:\Users\용은\...`)에 두면 탐색기가 아이콘 리소스를 못 읽어 바로가기가 빈 문서로 보일 수 있다. 한글 없는 경로에 둬서 회피. 아이콘은 `assets/icon.ico` 를 exe 에 임베드.
- 인증 상태는 `%LOCALAPPDATA%\CMFWatch\.watch_state.json` 에 저장(frozen 임시폴더 초기화 회피). 터치 없이도 재연결되지만 저장돼 있으면 더 빠름.
- 아이콘 다시 만들기: `python assets/make_icon.py`.

### 3. 버튼/크라운으로 메뉴 이동·선택 (터치 대체) — 조사 필요, 신중
솔직한 평가:
- 스톡 펌웨어의 버튼은 "짧게=앱 리스트 진입, 길게=전원 메뉴" 수준이다. 모든 화면의 스크롤·선택을 버튼으로 **전면 대체**하려면 **펌웨어 수정**이 필요하다(설정 토글이 아님).
- **먼저 확인할 것**: 이 워치엔 **회전 크라운**이 있다(에뮬레이터가 crown 회전·누름을 입력으로 모델링). 스톡에서도 크라운을 돌리면 일부 화면이 이미 스크롤될 수 있다 → 집에서 직접 눌러보고/돌려봐서 어디까지 조작되는지 먼저 파악. 생각보다 많이 될 수도 있다.
- 전면 대체 경로(모두 브릭 위험):
  - **figOS** (`fmctools/figOS`): 워치 OS 자체를 교체. WP2 빌드 `1.0.0.73-figos.51`은 "실기 테스트됨"으로 표기 → 가장 유망하나 드라스틱.
  - **패치 스톡 펌웨어** (`fmctools/cmf-watch-sdk`): WP2 `1.0.0.73-wp2.20`은 현재 "에뮬레이터 전용"(실기 미검증).
- 안전망: 우리가 authkey를 확보해서 BLE로 공장초기화(`/rescue`)가 가능하다. 단, 펌웨어 손상 후 물리 복구는 공식 미검증.
- **결론**: 당장 플래시하지 말 것. 먼저 (a) 스톡 크라운으로 어디까지 되는지 테스트 → (b) figOS WP2 문서·이슈 조사 → (c) 에뮬레이터에서 검증 → 그 다음에 실기 적용 여부 결정.

## 참고 링크
- 기술 문서: https://cmf.arnv.dev/devices/cmf-watch-pro-2/
- FMC: https://fmc.tools · 편집기 `/editor` · 도움말 `/help` · 복구 `/rescue`
- 관련 저장소: `fmctools/cmf-watch-utils`, `fmctools/fmc`, `fmctools/companion`, `fmctools/cmf-watch-sdk`, `fmctools/figOS`
