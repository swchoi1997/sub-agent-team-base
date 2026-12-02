# `research` 플러그인 (v0.2.0)

딥리서치 → 풍부한 Markdown 보고서 → **지식 베이스 스타일의 시각적 HTML 설명 페이지**를 한 번에 만듭니다.

## 사용

```
/research:report "상품 조회 API가 느린데 캐시로 해결될까?"   # 조사 → report.md → report.html
/research:explain docs/research/2026-12-02-api-cache/report.md   # 기존 md를 HTML로만 변환
```

모델 자동 호출이 켜져 있어서 "~ 분석해서 md로 저장하고 html로 설명해줘"라고 말해도 실행됩니다.
결과물: `docs/research/<날짜>-<slug>/report.md`, `report.html`

## 조사: 어디서나 같은 품질

내장 `deep-research` 스킬 유무와 관계없이 항상 `references/research-method.md`의 방법을 따릅니다.

1. **계획**: 무엇·어떻게·왜·얼마나·비교·실사례·역사·비판·전망 관점으로 하위 질문 6–10개
2. **병렬 수집**: 하위 질문마다 서브에이전트가 출처 5개 이상을 읽고 근거·수치·신뢰도를 정리
3. **공백 점검 + 2차 수집**: 근거가 부족한 관점, 출처가 하나뿐인 수치, 서로 다른 주장을 다시 조사
4. **종합**: 발견 6–10개, 비교표·타임라인·사례·용어집 작성

최소 기준: 출처 15개 이상(1차 자료 5개 이상), 구체적 수치 10개 이상, 사례 2개 이상, 비판 1개 이상.
못 채우면 보고서의 "Open questions"에 이유를 적습니다. `deep-research`가 있으면 2단계 수집에만 보조로 씁니다.

## HTML: 요약·예시 먼저, 그다음 그림으로 깊이

| 순서 | 구성 |
|---|---|
| 상단 | 결론을 문장으로 쓴 제목 · 초록 · 조사 정보 · **개념 지도**(핵심 개념 4–7개의 관계도) |
| `#summary` | 한 줄 결론 · 핵심 3가지(출처 표시) · 핵심 수치 3개(게이지) |
| `#example` | 실제 값으로 따라가는 단계별 예시 · 전/후 비교 |
| `#details` | **보고서의 발견 하나당 챕터 하나**: 제목 + 한 줄 요지 + 3문장 이내 + 그림 + 핵심 포인트 + "깊이 읽기" |
| `#glossary` · `#sources` | 용어집(본문에서 마우스를 올리면 뜻 표시) · 번호 출처 |

- 그림 컴포넌트: 흐름도, 단계 예시, 전/후, 점수표(게이지), 사분면, 막대, 도넛, 계층도, 타임라인, 오해 vs 사실, 탭, SVG 구성도
- 반응형(데스크톱은 고정 사이드 목차, 모바일은 서랍 목차) · 읽기 진행바 · 라이트/다크 전환 · 외부 리소스 없는 단일 파일
- `frontend-design` 스킬이 있으면 디자인 단계에서 실행해 주제에 맞게 색·글꼴·개념 지도를 조정합니다. 페이지 구조와 커버리지 규칙은 그대로 유지합니다.
- 검사기가 보고서 대비 챕터 수·출처 수·용어 누락과 챕터별 그림 유무를 확인합니다.

## 구성

| 경로 | 내용 |
|---|---|
| `skills/report/` | `/research:report` — 조사 → md → html |
| `skills/explain/` | `/research:explain` — md → html |
| `references/research-method.md` | 4단계 조사 방법과 최소 기준 |
| `references/html-guidelines.md` | 커버리지 규칙, 글쓰기, 내용별 그림 선택표, 디자인 원칙 |
| `templates/report.md` | 보고서 틀 |
| `templates/explainer.html` | HTML 틀 (샘플 주제로 모든 컴포넌트 시연 — 브라우저로 열어 보세요) |
| `scripts/check-explainer.py` | 구조·커버리지 검사 (`python3 check-explainer.py report.html report.md`) |

## 단일 스킬 버전

플러그인 없이 쓰려면 저장소 루트의 [`skills/research-report/`](../../skills/research-report/)를 쓰세요.
같은 방법·템플릿·검사기가 스킬 하나에 들어 있습니다.
