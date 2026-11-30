# sub-agent-team-base — `company` 플러그인

Claude Code 서브에이전트로 "AI 회사"를 꾸려 프로젝트를 진행하는 플러그인입니다.
서비스 요청 한 번이면 기획팀이 PRD와 로드맵을 만들고, 사람이 한 번 검토한 뒤,
기능마다 개발팀 → QA팀 → 커밋을 자동으로 반복합니다. 신규 프로젝트와 기존 프로젝트 모두에 붙여 쓸 수 있습니다.

## 설치

```
/plugin install company --marketplace swchoi1997/sub-agent-team-base
```

(이전 버전 Claude Code: `/plugin marketplace add swchoi1997/sub-agent-team-base` → `/plugin install company@sub-agent-team-base`)

## 사용

```
/company:init                         # 프로젝트마다 1회: 분석 → docs/company/profile.md, CLAUDE.md 섹션, db-guard 훅
/company:run "이런 서비스 만들어줘"    # 기획 → ★검토 → 기능별 개발·QA·커밋 → 마케팅 검토 → 완료 보고
/company:feature "결제 기능 추가"      # 짧은 스펙 → ★승인 → 개발·QA·커밋
/company:bugfix "로그인 500 에러"      # 재현 테스트 → 원인 분석·수정 → QA → 커밋
/company:resume                       # 멈춤·승인·세션 끊김 후 이어서
/company:status                       # 현재 roadmap 표와 멈춤 사유
```

기획 검토가 끝나면 스킬이 `/goal` 문장을 보여줍니다. 자리를 비울 때 그 문장으로 `/goal`을 설정하면 끝까지(또는 멈춤 조건까지) 진행합니다.

## 조직

```
메인 세션 = 총괄 (승인·위험 작업 실행·커밋은 여기서만)
├ 기획팀장 plan-lead → plan-researcher, plan-analyst, plan-planner
├ 개발팀장 dev-lead  → dev-backend, dev-frontend, dev-mobile, dev-infra (profile에서 켠 역할만)
├ QA팀장   qa-lead   → qa-tester, qa-reviewer
└ 마케팅   mkt-marketer
```

- **팀장 모드 / 평면 모드 자동 선택**: 서브에이전트 중첩 깊이가 2 이상이면 팀장이 팀원을 지휘하고,
  1이면(클라우드 세션 등) 메인 세션이 같은 팀장 플레이북을 직접 수행합니다.
- **승인 정책**: DB는 SELECT만 자유, 나머지는 전부 사람 승인(임시 테스트 DB 예외). 서브에이전트는 승인 대상을
  실행하지 않고 보고하며, 메인 세션이 승인받아 실행합니다. 프로젝트의 db-guard 훅이 DB 쓰기·마이그레이션 명령에
  권한 확인을 한 번 더 띄웁니다.
- **품질 관문**: QA는 테스트 + 네거티브 테스트 + 앱 실제 기동 확인 + 코드 리뷰 + 위험 변경 감사, 커밋 전에는 메인이
  테스트를 직접 다시 돌립니다. push와 PR은 사람이 합니다.

## 구성

| 경로 | 내용 |
|---|---|
| `.claude-plugin/marketplace.json` | 마켓플레이스 |
| `plugins/company/agents/` | 에이전트 13개 |
| `plugins/company/skills/` | `/company:*` 스킬 6개 |
| `plugins/company/playbooks/` | 공통 규칙, 총괄·팀장 절차 (두 모드 공용) |
| `plugins/company/templates/` | profile, prd, roadmap, qa-report, log 등 문서 틀 |
| `plugins/company/project-hooks/` | init이 프로젝트에 설치하는 db-guard 훅 |
| `plugins/company/vendor/` | 복사한 외부 스킬 (superpowers, anthropics/skills, marketingskills — 출처·라이선스는 `vendor/README.md`) |
| `docs/design.md` | 설계 문서 |
| `examples/` | 파일럿 안내 |
| `tests/` | db-guard 훅 테스트 (`bash tests/db-guard.test.sh`), starrocks 요약 스크립트 테스트 |
| `plugins/starrocks/` | StarRocks 실행 계획 분석 플러그인 (아래 참고) |

## 개발

```
claude plugin validate .                 # 마켓플레이스·플러그인 검증
bash tests/db-guard.test.sh              # 훅 테스트
claude --plugin-dir ./plugins/company    # 설치 없이 로컬 플러그인으로 실행
```

---

# `starrocks` 플러그인 — 쿼리 실행 계획 분석

StarRocks의 실행 계획·프로파일을 붙여 넣거나 파일/쿼리 ID를 주면, 병목을 수치 근거와 함께 짚고
우선순위가 매겨진 개선안(SQL 재작성, 통계, 힌트, 세션 변수, 테이블 설계)을 제시합니다.

```
/plugin install starrocks --marketplace swchoi1997/sub-agent-team-base
/starrocks:analyze-plan profile.txt        # 파일 경로, query_id, SQL 또는 출력 붙여넣기
```

| 입력 | 쿼리 실행 여부 | 주로 보는 것 |
|---|---|---|
| `EXPLAIN` | 안 함 | 플랜 모양, 파티션·태블릿 프루닝, 조인 분산 방식 |
| `EXPLAIN VERBOSE` / `EXPLAIN COSTS` | 안 함 | 추정 행 수, 통계 누락, 런타임 필터 |
| `EXPLAIN ANALYZE` / `ANALYZE PROFILE FROM` | 함 / 안 함 | 노드별 시간 비중, 추정 vs 실제 행 수, 메모리 |
| `SELECT get_query_profile('<id>')` | 안 함 | 오퍼레이터별 상세 지표, 스큐, IO, 네트워크, 스케줄링 |

- SQL만 주면 `EXPLAIN`류는 직접 실행할 수 있고, 쿼리를 실제로 돌리는 `EXPLAIN ANALYZE`는 먼저 묻습니다. DML/DDL은 실행하지 않습니다.
- 긴 프로파일은 `scripts/sr_digest.py`(표준 라이브러리만 사용)로 요약한 뒤 분석합니다:
  `python3 plugins/starrocks/skills/analyze-plan/scripts/sr_digest.py <file>`
- 프로파일 받기: `mysql -h <fe> -P 9030 -u <user> -p -N -r -e "SELECT get_query_profile('<id>')" > profile.txt`
- 테스트: `bash tests/starrocks-digest.test.sh`

## 라이선스

MIT. `plugins/company/vendor/` 아래 파일은 각 원본 라이선스(MIT, Apache-2.0)를 따릅니다.
