# faces

설치·테스트용 `.bin` 워치페이스를 여기에 둔다. **바이너리는 커밋하지 않는다**(`.gitignore`에서 `faces/*.bin` 제외).

받는 곳:
- [FMC 스토어](https://fmc.tools) — 각 페이스 상세에서 `.bin` 다운로드
- [FMC 편집기](https://fmc.tools/editor) — 직접 디자인 후 `.bin` 내보내기
- 커뮤니티 모음(예): `github.com/mehadi/cmf-watch-faces`

설치:
```powershell
python -m uv run python tools/cmf_watch.py wf-flash --file faces/<이름>.bin --old-id <슬롯>
```
자세한 건 `../handoff/HANDOFF.md`.
