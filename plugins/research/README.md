# `research` 플러그인

딥리서치 → Markdown 보고서 저장 → **쉬운 HTML 설명 페이지** 생성을 한 번에 실행합니다.

## 사용

```
/research:report "상품 조회 API가 느린데 캐시로 해결될까?"   # 조사 → report.md → report.html
/research:explain docs/research/2026-12-02-api-cache/report.md   # 기존 md를 HTML로만 변환
```

두 스킬 모두 모델 자동 호출이 켜져 있어서 "~ 분석해서 md로 저장하고 html로 설명해줘"처럼 말해도 실행됩니다.

결과물 위치: `docs/research/<날짜>-<slug>/report.md`, `report.html`

## HTML 규칙

| 순서 | 섹션 | 내용 |
|---|---|---|
| 1 | `#summary` 요약 | 핵심 3줄 · 핵심 숫자 ≤3 · 한 줄 결론 |
| 2 | `#example` 예시 | 구체적 시나리오 1개 (전/후, 입력→출력, 코드) |
| 3 | `#details` 상세 | 섹션마다 제목 + 3문장 이내 + 그림 1개 |
| 4 | `#sources` 출처 | 번호 링크 |

- 글은 짧게, 설명은 그림(흐름도, SVG 구성도, 막대, 비교표, 카드, 타임라인)으로.
- 긴 설명은 `<details>`(더 보기)로 접어 둡니다.
- 외부 리소스 없는 단일 파일, 라이트/다크 모드, 모바일 대응.

## 구성

| 경로 | 내용 |
|---|---|
| `skills/report/` | `/research:report` — 조사 → md → html 전체 흐름 |
| `skills/explain/` | `/research:explain` — md → html |
| `templates/report.md` | 보고서 틀 |
| `templates/explainer.html` | HTML 틀 (샘플 내용으로 모든 컴포넌트 시연 — 브라우저로 열어 보세요) |
| `references/html-guidelines.md` | 글쓰기·그림 선택 규칙 |
| `scripts/check-explainer.sh` | 섹션 순서·그림 수·외부 리소스 검사 |

조사 단계는 `deep-research` 스킬(예: `anthropic-skills:deep-research`)이 있으면 그것을 쓰고,
없으면 서브에이전트/웹 검색으로 직접 조사합니다.

## 단일 스킬 버전

플러그인 없이 쓰고 싶으면 저장소 루트의 [`skills/research-report/`](../../skills/research-report/)를 쓰세요.
조사 → md → html 전체 흐름과 md → html 변환이 스킬 하나에 들어 있고, 템플릿·가이드·검사 스크립트도 함께 들어 있습니다.
