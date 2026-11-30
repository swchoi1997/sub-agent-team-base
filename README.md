# starrocks — StarRocks 실행 계획 분석 플러그인 (Claude Code)

StarRocks의 아래 출력을 분석해서 병목을 수치 근거와 함께 짚고, 우선순위가 매겨진 개선안을 제시합니다.

| 입력 | 쿼리 실행 여부 | 주로 보는 것 |
|---|---|---|
| `EXPLAIN` | 안 함 | 플랜 모양, 파티션·태블릿 프루닝, 조인 분산 방식 |
| `EXPLAIN VERBOSE` / `EXPLAIN COSTS` | 안 함 | 추정 행 수, 통계 누락, 런타임 필터 |
| `EXPLAIN ANALYZE` / `ANALYZE PROFILE FROM` | 함 / 안 함 | 노드별 시간 비중, 추정 vs 실제 행 수, 메모리 |
| `SELECT get_query_profile('<id>')` | 안 함 | 오퍼레이터별 지표, 스큐, IO, 네트워크, 스케줄링 |

인터넷 연결이 필요 없습니다(폐쇄망 가능). 요약 스크립트는 Python 3 표준 라이브러리만 씁니다.

## 설치 (폐쇄망, 셋 중 하나)

zip을 풀어 원하는 위치에 둡니다. 아래 예시는 `~/claude-plugins/starrocks-plugin`.

```bash
mkdir -p ~/claude-plugins
unzip starrocks-plugin.zip -d ~/claude-plugins
# GitHub에서 받은 zip이면 폴더 이름이 sub-agent-team-base-starrocks-plugin 일 수 있습니다 — 그 경로를 쓰면 됩니다
```

### 방법 1. 로컬 마켓플레이스로 설치 (권장: 한 번 설치하면 계속 켜져 있음)

Claude Code 안에서:
```
/plugin marketplace add ~/claude-plugins/starrocks-plugin
/plugin install starrocks@starrocks-local
```
터미널에서는 같은 명령을 `claude plugin marketplace add ...`, `claude plugin install ...`로 실행해도 됩니다.
설치 후 Claude Code를 다시 시작하세요. 사용: `/starrocks:analyze-plan <파일>`

업데이트: 새 zip으로 폴더를 덮어쓴 뒤 `/plugin marketplace update starrocks-local` → `/plugin update starrocks@starrocks-local`
(또는 `/plugin uninstall starrocks@starrocks-local` 후 다시 install).

### 방법 2. 스킬 폴더만 복사 (가장 단순)

```bash
mkdir -p ~/.claude/skills
cp -r ~/claude-plugins/starrocks-plugin/skills/analyze-plan ~/.claude/skills/
```
사용: `/analyze-plan <파일>` (플러그인 접두어 없음). 특정 프로젝트에서만 쓰려면 `~/.claude/skills` 대신
`<프로젝트>/.claude/skills/`에 복사합니다.

### 방법 3. 설치 없이 한 번만 써보기

```bash
claude --plugin-dir ~/claude-plugins/starrocks-plugin
```

## Windows에서 설치

플러그인 폴더는 **아무 곳에나** 둬도 됩니다(권장: `C:\Users\<사용자>\claude-plugins\starrocks-plugin`).
Claude Code 설정 폴더는 `C:\Users\<사용자>\.claude` 입니다(`%USERPROFILE%\.claude`).

1. zip을 `C:\Users\<사용자>\claude-plugins\` 에 압축 해제
   → `C:\Users\<사용자>\claude-plugins\starrocks-plugin\.claude-plugin\plugin.json` 이 보이면 정상
   (GitHub zip이면 폴더 이름이 `sub-agent-team-base-starrocks-plugin` — 이름을 `starrocks-plugin`으로 바꾸거나 그 경로 사용)
2. 아래 중 하나

**방법 1 (권장)** — Claude Code 안에서, 경로는 슬래시(`/`)로:
```
/plugin marketplace add C:/Users/<사용자>/claude-plugins/starrocks-plugin
/plugin install starrocks@starrocks-local
```

**방법 2** — 스킬 폴더만 복사 (PowerShell):
```powershell
New-Item -ItemType Directory -Force "$env:USERPROFILE\.claude\skills" | Out-Null
Copy-Item -Recurse "$env:USERPROFILE\claude-plugins\starrocks-plugin\skills\analyze-plan" "$env:USERPROFILE\.claude\skills\"
```
→ 최종 위치: `C:\Users\<사용자>\.claude\skills\analyze-plan\SKILL.md`

**방법 3** — `claude --plugin-dir "C:/Users/<사용자>/claude-plugins/starrocks-plugin"`

Windows 참고:
- Python: `python3`가 없거나 Microsoft Store가 뜨면 스킬이 `py -3` / `python`으로 대신 실행합니다. Python이 아예 없으면 스크립트 없이 원문을 읽어 분석합니다.
- PowerShell에서 `mysql ... > plan.txt`로 저장하면 UTF-16 파일이 되는데, 그대로 읽을 수 있습니다(UTF-8 / cp949도 지원).
- 파일 경로는 `"C:/Users/me/plan.txt"`처럼 따옴표 + 슬래시로 주면 가장 안전합니다.

## 사용법

```
/starrocks:analyze-plan ./plan.txt          # 파일 경로
/starrocks:analyze-plan 4e8e7e77-9e3b-...   # query_id (mysql 클라이언트·접속 정보가 있으면 직접 조회)
/starrocks:analyze-plan select ... from ... # SQL (EXPLAIN류는 직접 실행, EXPLAIN ANALYZE는 먼저 물어봄)
```
명령 없이 "이 파일 실행계획 분석해줘: ./plan.txt"라고 하거나 출력을 그냥 붙여 넣어도 동작합니다.

파일로 받는 방법:
```bash
mysql -h <FE> -P 9030 -u <user> -p -N -r -e "EXPLAIN VERBOSE <sql>" > plan.txt
mysql -h <FE> -P 9030 -u <user> -p -N -r -e "SELECT get_query_profile('<query_id>')" > profile.txt
```
(`-r`은 줄바꿈을 그대로 유지합니다. 테두리가 있는 표 출력이나 `\n`이 이스케이프된 출력도 처리됩니다.)

query_id 얻기: `SET enable_profile = true;` 후 쿼리 실행 → `SELECT last_query_id();` 또는 `SHOW PROFILELIST;`

요약 스크립트만 따로 쓰기:
```bash
python3 skills/analyze-plan/scripts/sr_digest.py profile.txt
```

## 구성

| 경로 | 내용 |
|---|---|
| `.claude-plugin/plugin.json` | 플러그인 정보 |
| `.claude-plugin/marketplace.json` | 로컬 마켓플레이스 (방법 1용) |
| `skills/analyze-plan/SKILL.md` | 분석 절차와 보고 형식 |
| `skills/analyze-plan/references/` | EXPLAIN 읽는 법, 프로파일 지표, 증상→원인→해결 |
| `skills/analyze-plan/scripts/sr_digest.py` | 긴 출력 요약 스크립트 |
| `tests/` | `bash tests/starrocks-digest.test.sh` |

## 요구 사항

- Claude Code (사내 사용 가능한 모델 엔드포인트에 연결된 상태)
- Python 3 (요약 스크립트용; 없으면 스크립트 없이 원문을 직접 읽어 분석)
