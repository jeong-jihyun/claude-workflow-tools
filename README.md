# claude-workflow-tools

Claude가 자주 하는 반복 작업을 스크립트로 묶은 도구 모음입니다. 결과는 **요약만** 찍어서 토큰을 아낍니다.

| 도구 | 하는 일 | 쓰는 스킬 |
|---|---|---|
| `docs_digest/docs_digest.py` | 저장소 `docs/`의 docx·md·html을 짧은 요약본(`.claude/docs_digest.md`)으로. 원본이 안 바뀌면 다시 안 만듦 | docs-10-stage-build |
| `design_pack/design_pack.py` | 마크다운 4개 + 프로토타입 HTML → 같은 서식의 설계서 docx 4종 + 미리보기 PNG + 영문 zip | mobile-design-deliverables |
| `stage_report/stage_report.py` | 빌드·테스트 실행 → 바뀐 파일 요약 → 블로그 글 파일 작성 → 보고 요약 출력 (push는 안 함) | stage-finish-report |

## 준비

```bash
git clone --depth 1 https://github.com/jeong-jihyun/claude-workflow-tools.git ~/cwt
pip install python-docx pillow playwright && python -m playwright install chromium   # design_pack 미리보기용
# pandoc 필요 (Windows: winget install JohnMacFarlane.Pandoc)
```

## 사용 예

```bash
python ~/cwt/docs_digest/docs_digest.py --docs 저장소/docs
python ~/cwt/design_pack/design_pack.py --src 작업폴더 --prj PRJ-0025 --name "노쇼 방지 예약 알림" --ver v2.0 --zip noshow-zero-mobile-design_v2.0.zip
python ~/cwt/stage_report/stage_report.py --repo 저장소 --stage 3 --title "3단계: 예약 등록" --done "예약 등록 화면" --check "폰에서 예약 저장" --url https://앱.vercel.app --blog 블로그저장소
```

`design_pack` 작업폴더에는 `ui.md`, `features.md`, `api.md`, `design-system.md`, `prototype.html`을 둡니다.

## 기록

- 만든 날: 2026-12-02
- 만든 대화: "자주 문의한 내용 분석해 스킬 제작" 요청 (Claude 세션 https://claude.ai/code/session_01H7kZjp6YkhsV6Q8sfhhAyh)
- 시험: noshow-prevention-booking-reminder 저장소 docs로 세 도구 모두 실제 실행해 확인
