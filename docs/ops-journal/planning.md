# AI Agent 기반 운영 일지 자동화: 기획 문서

| 항목 | 내용 |
|---|---|
| 문서 상태 | Draft v0.1 |
| 작성일 | 2026-12-01 |
| 범위 | 1차(수집·해석·이슈 연결·담당자 코멘트), 2차(RAG·코멘트 자동 작성) |
| 핵심 결정 | 일지 수치는 **Grafana의 가공 지표**를 기준으로 하고, 원인 조사에는 **OpenSearch 원본**을 쓴다 |

---

## 목차
1. [배경과 목표](#1-배경과-목표)
2. [범위와 비범위](#2-범위와-비범위)
3. [설계 원칙](#3-설계-원칙)
4. [전체 아키텍처](#4-전체-아키텍처)
5. [데이터 소스](#5-데이터-소스)
6. [핵심 과제: Grafana 가공 지표를 정확히 가져오기](#6-핵심-과제-grafana-가공-지표를-정확히-가져오기)
7. [Phase 0: 패널 인벤토리와 지표 카탈로그](#7-phase-0-패널-인벤토리와-지표-카탈로그)
8. [수집(Collector) 상세](#8-수집collector-상세)
9. [파싱(Parser) 상세](#9-파싱parser-상세)
10. [지표 요약과 상태 판정](#10-지표-요약과-상태-판정)
11. [AI Agent 설계](#11-ai-agent-설계)
12. [담당자 검토 UX와 피드백 수집](#12-담당자-검토-ux와-피드백-수집)
13. [데이터 모델 (저장 스키마)](#13-데이터-모델-저장-스키마)
14. [2차: RAG와 코멘트 자동 작성](#14-2차-rag와-코멘트-자동-작성)
15. [보안·운영·비용](#15-보안운영비용)
16. [평가 체계](#16-평가-체계)
17. [모듈 구성과 기술 스택](#17-모듈-구성과-기술-스택)
18. [일정과 마일스톤](#18-일정과-마일스톤)
19. [리스크와 대응](#19-리스크와-대응)
20. [오픈 이슈 (결정 필요)](#20-오픈-이슈-결정-필요)

---

## 1. 배경과 목표

### 1-1. 현재 문제
- 운영 담당자가 매일 Grafana 대시보드를 하나씩 열어 확인하고, 수치를 옮겨 적고, 해석을 쓴다.
- 등록된 이슈와 지표 변화를 연결하는 일이 담당자의 기억과 경험에 달려 있다.
- 쌓인 일지는 검색이나 재활용이 어려워, "예전에 비슷한 일이 있었는지"를 찾기 힘들다.

### 1-2. 목표
| 구분 | 목표 | 측정 지표 |
|---|---|---|
| 1차 | 수치 수집·해석·이슈 연결 자동화 | 일지 작성 시간 감소율, 이슈 매칭 정밀도 |
| 1차 | 담당자 판단을 구조화된 데이터로 축적 | 구조화 필드 입력률 |
| 2차 | 과거 일지 기반 코멘트 자동 작성 | 초안 무수정 승인율 |
| 2차 이후 | 정상인 날 자동 게시 | 자동 게시 비율, 사후 정정률 |

### 1-3. 기대 효과
- 담당자 역할을 **작성자 → 검토자 → 예외 처리자**로 단계적으로 바꾼다.
- 운영 지식(판단 기준, 원인 패턴)이 사람에게만 있지 않고 시스템에 쌓인다.

---

## 2. 범위와 비범위

### 범위 (In Scope)
- Grafana 대시보드 패널의 가공 지표 수집 (수치 + 이미지)
- 규칙 기반 이상 탐지와 지표 요약
- LLM 기반 지표 해석, 이슈 연관성 판정, 코멘트 초안 생성
- 담당자 검토·수정 UI(또는 폼)와 피드백 수집
- 일지 게시와 구조화 저장, 2차 RAG

### 비범위 (Out of Scope)
- 실시간 알람·장애 대응 (기존 Alerting 체계를 그대로 유지)
- 자동 조치 (재시작, 롤백 등 시스템 변경)
- Grafana 대시보드 자체의 재설계 (단, 6-5의 권장 사항은 별도 과제로 제안)

---

## 3. 설계 원칙

1. **수치는 코드가 계산하고, AI는 해석만 한다.**
   - LLM이 그래프 이미지를 읽으면 수치를 잘못 읽거나 지어낼 위험이 크다.
   - 모든 수치, 변화율, 이상 여부는 결정적 코드로 계산한 뒤 LLM에 넘긴다.
2. **일지 수치는 Grafana 가공 지표가 기준이다.**
   - 운영자가 실제로 보는 값과 일지의 값이 같아야 신뢰가 생긴다.
   - 가공 로직을 다시 구현하지 않고, Grafana가 계산하는 결과를 최대한 그대로 쓴다.
3. **자유형 Agent보다 워크플로 + LLM 노드**
   - 매일 같은 절차를 돌기 때문에, 고정 파이프라인 안에서 LLM이 필요한 단계만 맡는 편이 안정적이고 디버깅하기 쉽다.
4. **사람의 판단은 구조화해서 저장한다.**
   - 2차의 품질은 1차에서 쌓은 데이터의 품질로 결정된다.
5. **실패해도 일지는 나온다.**
   - LLM이나 일부 패널 수집이 실패해도 수치표와 캡처로 된 일지는 생성한다.
6. **모든 결과는 재현할 수 있어야 한다.**
   - 사용한 쿼리, 입력 데이터, 프롬프트 버전, 모델을 함께 저장한다.

---

## 4. 전체 아키텍처

```
                ┌─────────────────────────────────────────────────────────┐
                │                    Scheduler (매일 09:15)                │
                └───────────────┬─────────────────────────────────────────┘
                                ▼
┌──────────────┐   ┌──────────────────┐   ┌──────────────┐   ┌────────────────┐
│ Metric       │──▶│ Collector        │──▶│ Parser       │──▶│ Summarizer     │
│ Catalog(YAML)│   │ - ds/query (A)   │   │ - frames     │   │ - 기준선 비교   │
└──────────────┘   │ - transforms (B) │   │ - 정규화      │   │ - 상태 판정     │
                   │ - browser CSV (C)│   │ - 단위 통일   │   │ (규칙 기반)     │
                   │ - render PNG     │   └──────────────┘   └───────┬────────┘
                   └──────────────────┘                              │
                         ▲ Grafana                                   ▼
                                                     ┌───────────────────────────┐
  OpenSearch (원본) ───────▶ Evidence Collector ────▶│ Interpreter (LLM)         │
  배포/알람/annotation ───▶ Context Collector ─────▶│ Issue Matcher (코드+LLM)   │
  이슈 트래커 ────────────▶ Issue Candidate Search ─▶│ Drafter (LLM)             │
                                                     └─────────────┬─────────────┘
                                                                   ▼
                                                     ┌───────────────────────────┐
                                                     │ Human Review (구조화 폼)   │
                                                     └─────────────┬─────────────┘
                                                                   ▼
                                         ┌─────────────────────────────────────────┐
                                         │ Publish (일지 게시) + Store (OpenSearch) │
                                         │  → 2차 RAG / 평가 데이터로 재사용         │
                                         └─────────────────────────────────────────┘
```

### 단계별 책임
| 단계 | 담당 | 결정적? | 출력 |
|---|---|---|---|
| Collector | 코드 | ✅ | 패널별 원시 응답, PNG |
| Parser | 코드 | ✅ | 정규화된 long-format 테이블 |
| Summarizer | 코드 | ✅ | Metric Summary JSON, 상태 |
| Evidence/Context | 코드 | ✅ | 원본 로그 근거, 배포·알람 목록 |
| Interpreter | LLM | ❌ | 지표 해석 문장 |
| Issue Matcher | 코드(후보) + LLM(판정) | 부분 | 연관 이슈, 근거, 신뢰도 |
| Drafter | LLM | ❌ | 일지 초안, 코멘트 초안 |
| Human Review | 사람 | - | 최종 코멘트, 구조화 필드, 피드백 |
| Publish/Store | 코드 | ✅ | 게시된 일지, 저장 문서 |

---

## 5. 데이터 소스

| 소스 | 가져오는 것 | 방법 | 용도 |
|---|---|---|---|
| **Grafana** (주 소스) | 가공 지표 수치 | `POST /api/ds/query` | 일지 수치 |
| Grafana | 대시보드·패널 정의 | `GET /api/dashboards/uid/{uid}` | 쿼리, 변환, 단위, 임계치 |
| Grafana | 패널 이미지 | `GET /render/d-solo/...` | 일지 첨부 |
| Grafana | annotation (배포 표시 등) | `GET /api/annotations` | 변화 원인 컨텍스트 |
| Grafana | 알람 이력 | Alerting API (state history) | 심각도, 이슈 매칭 |
| OpenSearch | 원본 로그 | 직접 쿼리 (읽기 전용) | 이상 구간 근거 (Top 에러, 엔드포인트) |
| CI/CD | 배포·변경 이력 | 배포 시스템 API 또는 annotation | 원인 추정 |
| 이슈 트래커 | 이슈 목록, 상태, 필드 | 트래커 API | 이슈 매칭 |
| 운영 캘린더 | 이벤트, 배치, 점검, 공휴일 | 캘린더/시트 | 예상된 변화를 이상으로 보지 않기 |
| 과거 일지 | 기존 수기 일지 | 백필 | RAG 초기 데이터, 문체 기준 |

### 인증
- Grafana: **Service Account 토큰 (Viewer 권한)**. 조회만 하므로 Editor 권한은 필요 없다.
- OpenSearch: 대상 인덱스만 읽을 수 있는 계정.
- 비밀 값은 Secret Manager나 환경 변수로 관리하고, 코드와 저장소에 넣지 않는다.

---

## 6. 핵심 과제: Grafana 가공 지표를 정확히 가져오기

### 6-1. Grafana에서 "가공"이 일어나는 위치
가공은 네 군데서 일어날 수 있고, **위치에 따라 API로 받는 값이 화면 값과 달라질 수 있다.** 이 기획에서 가장 중요한 기술 과제다.

| # | 가공 위치 | 예시 | `/api/ds/query` 결과에 반영? |
|---|---|---|---|
| ① | 쿼리 단계 (OpenSearch 집계) | date_histogram, terms, percentiles, bucket_script, PPL | ✅ 반영 |
| ② | Server-side Expressions | Math (`$A / $B * 100`), Reduce, Resample, Threshold | ✅ 반영 (expression 쿼리도 함께 전송) |
| ③ | **Panel Transformations** | Calculate field, Join by field, Group by, Filter by value, Organize fields | ❌ **미반영 (브라우저에서 처리)** |
| ④ | 패널 표시 옵션 | Stat 패널 `reduceOptions.calcs` (last, mean …), unit, decimals, value mapping | ❌ 미반영 |

### 6-2. 수집 경로 A: API 직접 호출 (기본 경로)
- **대상**: ①·②만 쓰는 패널
- **방법**: 패널 JSON의 `targets[]`(expression 포함)를 `/api/ds/query`로 그대로 실행한다.
- ④ 표시 옵션은 패널 JSON의 `options.reduceOptions`, `fieldConfig`를 읽어 코드에서 같은 방식으로 적용한다.
- **장점**: 빠르고, 안정적이고, 화면 값과 일치한다.

### 6-3. 수집 경로 B: Transformation을 코드로 재현
- **대상**: 단순한 Transformation을 쓰는 패널
- **방법**: 패널 JSON의 `transformations[]`를 순서대로 읽어 pandas로 적용한다.
- **1차 지원 대상 Transformation**

| Transformation id | 설명 | 구현 난이도 |
|---|---|---|
| `reduce` | 시리즈를 last/mean/max 등으로 축약 | 낮음 |
| `calculateField` | 필드 간 연산 (binary, reduceRow) | 중간 |
| `merge` | 여러 프레임 병합 | 낮음 |
| `joinByField` (구 `seriesToColumns`) | 공통 필드(Time 등)로 조인 | 중간 |
| `organize` | 필드 이름 변경, 숨김, 순서 | 낮음 |
| `filterByValue` | 값 조건으로 행 필터 | 중간 |
| `groupBy` | 그룹별 집계 | 중간 |
| `seriesToRows` | 시리즈 → 행 변환 | 낮음 |

- 지원하지 않는 Transformation이 나오면 **경로 C로 자동 전환하고 경고 로그를 남긴다.**

### 6-4. 수집 경로 C: 헤드리스 브라우저 (Fallback)
- **대상**: 복잡한 Transformation 패널, 경로 B 검증
- **방법**: Playwright로 `d/{uid}?viewPanel={id}&from=..&to=..&var-..` 를 열고, Inspect → Data에서 **"Apply panel transformations"** 를 켠 상태로 CSV를 다운로드한다.
- **장점**: 화면 값과 100% 일치한다.
- **단점**: 느리고, Grafana UI가 바뀌면 깨지기 쉽다. 소수 패널에만 쓴다.
- **운영 규칙**: 경로 C 패널 수를 지표로 관리하고, 줄여 나가는 것을 목표로 한다.

### 6-5. 중장기 권장 사항
일지에 쓰는 핵심 지표의 Transformation은 **Expressions나 OpenSearch 쪽(집계 쿼리, transform 작업으로 만든 요약 인덱스)으로 옮기는** 것을 권장한다.
- 모든 패널이 경로 A로 수렴해 수집이 단순해진다.
- 다른 시스템(알람, 리포트)도 같은 정의의 값을 쓸 수 있다.

### 6-6. 경로 검증 절차
1. 샘플 날짜 3~5일을 고른다 (평일, 주말, 장애일 포함).
2. 패널마다 경로 A·B 결과와 경로 C(CSV) 결과를 대조한다.
3. 오차가 0이거나 표시 반올림 이내인 패널만 A·B로 확정한다.
4. 대조 결과를 `inventory/validation_report.csv`로 남긴다.

---

## 7. Phase 0: 패널 인벤토리와 지표 카탈로그

### 7-1. 패널 인벤토리 스크립트
대상 대시보드를 크롤링해 패널별 특성을 정리하고, 수집 경로를 자동으로 판정한다.

```
GET /api/search?type=dash-db&tag=ops-journal      # 대상 대시보드 목록
GET /api/dashboards/uid/{uid}                     # 대시보드 JSON
  → dashboard.panels[]
     ├─ type == "row" 이고 collapsed 이면 row.panels[] 재귀 탐색
     ├─ libraryPanel 참조면 GET /api/library-elements/{uid} 로 본문 조회
     └─ templating.list[] → 변수 정의
```

**출력 컬럼 (패널 1개 = 1행)**

| 컬럼 | 설명 |
|---|---|
| dashboard_uid / dashboard_title | 대시보드 식별 |
| panel_id / panel_title / panel_type | timeseries, stat, table, gauge, bargauge … |
| datasource_uid / datasource_type | 패널 또는 target 단위 |
| query_kind | lucene / ppl / raw_data / logs |
| variables_used | `$env`, `$service` 등 |
| has_expressions | `__expr__` target 유무 |
| transformations | id 목록 |
| reduce_calcs | stat 계열 패널의 calcs |
| unit / decimals / thresholds | fieldConfig.defaults |
| time_override | timeFrom / timeShift |
| **collect_path** | A / B / C 자동 판정 |

**경로 판정 규칙**
```
if transformations 없음                         → A
elif 모든 transformation ∈ 지원 목록(6-3)        → B
else                                             → C
```

### 7-2. 지표 카탈로그 (`config/metric_catalog.yaml`)
인벤토리에서 일지에 넣을 패널을 골라, 사람이 의미를 채운다. **Interpreter가 쓰는 핵심 컨텍스트**다.

```yaml
- key: api_error_rate                  # 안정 식별자 (panel_id는 바뀔 수 있음)
  dashboard_uid: abc123
  panel_id: 12
  panel_title: "API 에러율"             # 제목이 바뀌면 드리프트 경고
  refIds: [B]                           # 일지에 쓸 결과 refId (expression 결과 등)
  series_by: [service]                  # 시리즈를 나누는 라벨
  series_filter: {service: "*"}
  variables: {env: prod}
  unit: percent
  reduce: [last, mean, max, p95]
  direction: higher_is_bad              # higher_is_bad | lower_is_bad | both
  normal_range: [0, 0.5]
  slo: 1.0
  baseline: [same_weekday_last_week, median_7d]
  anomaly_rules:
    delta_pct_attention: 30
    delta_pct_anomaly: 100
    min_duration_min: 5
  services: [order-api, payment-api]    # 이슈 매칭에 사용
  owner: 플랫폼팀
  include_in_journal: true
  description: >
    5xx 응답 비율. 0.5%를 넘으면 주의, 1%를 넘으면 SLO 위반.
    배치 시간대(02:00~03:00)에는 일시적으로 오를 수 있음.
  collect_path: A
```

### 7-3. 카탈로그 드리프트 감지
- 매 실행마다 카탈로그의 `panel_id`와 `panel_title`이 실제 대시보드와 일치하는지 확인한다.
- 다르면 일지에 "카탈로그 확인 필요"를 표시하고 담당자에게 알린다.
- 대시보드 JSON의 `version`을 저장해 두고, 바뀌면 인벤토리를 다시 실행하도록 권고한다.

---

## 8. 수집(Collector) 상세

### 8-1. 시간 구간
| 구간 | 정의 (예시) | 비고 |
|---|---|---|
| current | 전일 09:00 ~ 당일 09:00 KST | 설정값. 교대제면 교대 단위로 |
| baseline_wow | current를 7일 전으로 이동 | 지난주 같은 요일 |
| baseline_7d | current 직전 7일 (같은 시간대) | 중앙값 계산용 |

- 타임존은 `Asia/Seoul`로 고정한다. 저장은 UTC, 표시는 KST로 한다.
- 패널 JSON의 `timeFrom`/`timeShift`가 있으면 반영한다.
- OpenSearch 적재 지연을 고려해, 구간 종료 후 **N분(기본 15분) 뒤**에 실행한다.

### 8-2. `/api/ds/query` 요청 구성
```json
POST /api/ds/query
{
  "from": "1764543600000",
  "to":   "1764630000000",
  "queries": [
    {
      "refId": "A",
      "datasource": {"uid": "os-prod", "type": "grafana-opensearch-datasource"},
      "query": "service:order-api AND status:[500 TO 599]",
      "metrics": [{"id": "1", "type": "count"}],
      "bucketAggs": [{"id": "2", "type": "date_histogram", "field": "@timestamp",
                      "settings": {"interval": "auto"}}],
      "timeField": "@timestamp",
      "intervalMs": 60000,
      "maxDataPoints": 1440
    },
    {
      "refId": "B",
      "datasource": {"uid": "__expr__", "type": "__expr__"},
      "type": "math",
      "expression": "$A / $C * 100"
    }
  ]
}
```

### 8-3. 변수 치환
- **대시보드 변수(`$env`, `$service`, `${service:csv}`, `${service:regex}`)는 클라이언트가 직접 치환해야 한다.**
- 치환 값은 카탈로그의 `variables`에서 가져오고, 없으면 대시보드 `templating.list[].current` 값을 쓴다.
- 다중 값 변수(`All`)의 포맷(csv, regex, lucene, pipe)은 Grafana 규칙과 똑같이 구현한다.
- `$__interval`, `$__timeFilter` 같은 기본 매크로는 `intervalMs`와 from/to를 주면 Grafana가 처리한다.
- 치환하지 못한 `$변수`가 남아 있으면 요청 전에 실패 처리한다 (잘못된 값으로 조용히 성공하는 것 방지).

### 8-4. 호출 정책
| 항목 | 정책 |
|---|---|
| 병렬성 | 패널 단위 병렬, 동시 요청 최대 5개 (설정값) |
| 타임아웃 | 요청당 60초 |
| 재시도 | 3회, 지수 백오프 (2s, 4s, 8s). 5xx와 네트워크 오류만 재시도 |
| 부분 실패 | 실패한 패널은 `collect_status=failed`로 표시하고 나머지는 계속 진행 |
| 데이터 포인트 | `maxDataPoints`로 상한을 둔다. 24시간 × 1분 = 1440 |
| 원시 응답 저장 | 패널별 원시 JSON을 오브젝트 스토리지에 보관 (디버깅·재현용, 30일) |

### 8-5. 이미지 캡처
```
GET /render/d-solo/{uid}/_?orgId=1&panelId=12
    &from=1764543600000&to=1764630000000
    &width=1000&height=400&tz=Asia/Seoul&var-env=prod
```
- Grafana Image Renderer(플러그인 또는 원격 서비스)가 필요하다.
- PNG는 일지에 첨부한다. LLM에는 보조 입력으로만 쓰고, 수치 판단에는 쓰지 않는다.
- 렌더링이 실패해도 일지 생성은 계속한다.

### 8-6. 부가 컨텍스트 수집
| 항목 | API | 사용처 |
|---|---|---|
| annotation | `GET /api/annotations?from=..&to=..&tags=deploy` | 배포 시점 |
| 알람 이력 | Alerting state history API | 알람 발생 구간 |
| 배포 이력 | CI/CD API | 변경 내역 |
| 운영 캘린더 | 캘린더/시트 | 예정된 이벤트 |

---

## 9. 파싱(Parser) 상세

### 9-1. Grafana 응답 형식 (Data Frame JSON)
```json
{
  "results": {
    "A": {
      "status": 200,
      "frames": [
        {
          "schema": {
            "refId": "A",
            "name": "order-api",
            "fields": [
              {"name": "Time",  "type": "time",   "typeInfo": {"frame": "time.Time"}},
              {"name": "Value", "type": "number", "typeInfo": {"frame": "float64", "nullable": true},
               "labels": {"service": "order-api"},
               "config": {"unit": "percent", "displayNameFromDS": "order-api 5xx"}}
            ]
          },
          "data": {
            "values": [
              [1764543600000, 1764543660000],
              [0.12, null]
            ]
          }
        }
      ]
    }
  }
}
```

### 9-2. 파싱할 때 주의할 점
| 함정 | 대응 |
|---|---|
| `values`가 **열(column) 단위** 배열 | 필드별 배열을 zip해서 행으로 변환 |
| 시리즈마다 frame이 따로 생김 (terms 집계) | frame 단위로 시리즈 키를 만들어 이어 붙임 |
| 시리즈 이름이 `labels`, `config.displayNameFromDS`, `schema.name`에 흩어짐 | 우선순위: labels → displayNameFromDS → schema.name |
| wide 형식(한 frame에 여러 숫자 필드)과 long 형식이 섞임 | 숫자 필드마다 하나의 시리즈로 펼침 |
| `null`, `NaN`, 0의 구분 | null/NaN은 결측으로, 0은 값으로 처리. 결측률을 별도로 계산 |
| HTTP 200인데 `results.A.error`가 있음 | refId별 `error`/`status`를 반드시 확인 |
| `data.values`가 비어 있음 | `no_data`로 표시 (수집 실패와 구분) |
| 큰 정수, 시간 정밀도 | 시간은 epoch ms → tz-aware datetime |
| 테이블 패널 (raw_data, terms 결과) | 시간 필드가 없을 수 있음 → 스냅샷 지표로 처리 |

### 9-3. 처리 파이프라인
```
raw JSON
  → (1) frames_to_dataframes()    # frame → pandas DataFrame, 시리즈 키 부여
  → (2) apply_transformations()   # 경로 B일 때만, transformations[] 순서대로
  → (3) select_refids()           # 카탈로그 refIds만 남김
  → (4) normalize_units()         # percentunit(0~1) → percent(0~100), bytes, ms/s
  → (5) apply_series_filter()     # 카탈로그 series_by / series_filter
  → (6) to_long_format()          # 표준 테이블로 변환
  → (7) validate()                # pydantic 스키마 검증, 결측률 계산
```
경로 C(CSV)도 (3)부터 같은 파이프라인을 탄다.

### 9-4. 표준 테이블 (long format)
| 컬럼 | 타입 | 예 |
|---|---|---|
| journal_date | date | 2026-12-01 |
| window | enum | current / baseline_wow / baseline_7d |
| metric_key | string | api_error_rate |
| series_key | string | `service=order-api` |
| ts | datetime (UTC) | 2026-11-30T18:00:00Z |
| value | float \| null | 0.12 |
| unit | string | percent |
| source_path | enum | A / B / C |
| dashboard_version | int | 42 |

### 9-5. 단위 정규화 규칙
| Grafana unit | 정규화 결과 |
|---|---|
| `percentunit` | ×100 → `percent` |
| `ms`, `s`, `µs` | `ms`로 통일 |
| `bytes`, `decbytes`, `kbytes` | `bytes`로 통일 |
| `reqps`, `ops` | 그대로 |
| 미지정 | `none` (카탈로그 unit으로 덮어씀) |

---

## 10. 지표 요약과 상태 판정

### 10-1. Metric Summary (LLM 입력)
표준 테이블에서 시리즈별로 계산한다.

```json
{
  "metric_key": "api_error_rate",
  "series_key": "service=order-api",
  "unit": "percent",
  "direction": "higher_is_bad",
  "current":  {"last": 0.12, "mean": 0.31, "min": 0.05, "max": 2.4, "p95": 0.8},
  "baseline": {"wow_mean": 0.25, "median_7d": 0.22},
  "delta_pct": {"vs_wow": 24.0, "vs_7d": 40.9},
  "threshold": {
    "normal_range": [0, 0.5],
    "slo": 1.0,
    "breached": true,
    "breach_segments": [{"from": "03:10", "to": "03:25", "peak": 2.4, "duration_min": 15}]
  },
  "zscore_max": 4.2,
  "data_quality": {"missing_ratio": 0.0, "collect_status": "ok"},
  "context": {
    "deploys": [{"time": "03:05", "service": "order-api", "version": "v1.42.0"}],
    "alerts":  [{"time": "03:12", "rule": "OrderAPI5xxHigh", "state": "firing"}],
    "calendar": []
  },
  "status": "anomaly",
  "status_reasons": ["SLO 1.0% 초과 15분 지속", "7일 중앙값 대비 +40.9%"],
  "image": "panels/2026-12-01/api_error_rate.png"
}
```

### 10-2. 상태 판정 규칙 (규칙 기반)
| 상태 | 조건 (예시, 지표별로 카탈로그에서 조정) |
|---|---|
| `no_data` | 수집 실패, 또는 결측률 > 50% |
| `anomaly` | SLO 위반이 `min_duration_min` 이상 지속, 또는 변화율 ≥ `delta_pct_anomaly` |
| `attention` | 정상 범위를 벗어남, 또는 변화율 ≥ `delta_pct_attention`, 또는 z-score ≥ 3 |
| `normal` | 위에 해당하지 않음 |

- 운영 캘린더에 예정된 이벤트 구간과 겹치면 `attention`으로 낮추고 사유를 남긴다.
- 방향성(`direction`)을 반영한다. 예를 들어 처리량이 줄었을 때만 문제가 되는 지표가 있다.

### 10-3. 일지 단위 집계
- 전체 상태 = 패널 상태 중 가장 심각한 것
- 상태별 패널 수와 상위 이슈 지표 목록을 만든다 (요약 섹션용).

---

## 11. AI Agent 설계

### 11-1. Interpreter (지표 해석)
| 항목 | 내용 |
|---|---|
| 입력 | Metric Summary, 카탈로그 description, 컨텍스트(배포·알람·캘린더) |
| 출력 | 패널별 해석 1~3문장, 일지 전체 요약 |
| 규칙 | 수치는 **입력에 있는 값만 인용**. 원인은 "추정"으로 표시하고 근거를 함께 씀 |
| 호출 단위 | `normal` 패널은 묶어서 1회 호출로 요약, `attention`·`anomaly` 패널은 개별 상세 분석 (비용 차등) |
| 출력 형식 | JSON 스키마 강제 (`{metric_key, series_key, summary, suspected_causes[], evidence_refs[]}`) |
| 검증 | 출력에 나온 숫자가 입력에 있는지 코드로 대조한다. 없는 숫자가 있으면 재생성하거나 표시 |

### 11-2. Evidence Collector (근거 수집, 코드)
- `attention` 이상인 패널에 대해, 이상 구간의 OpenSearch 원본을 조회한다.
  - Top N 에러 메시지 (terms 집계, 정규화된 메시지 템플릿 기준)
  - 영향 받은 엔드포인트, 호스트, 리전
  - 이상 구간과 직전 같은 길이 구간의 비교
- 조회 쿼리는 카탈로그에 지표별 템플릿으로 정의한다 (`evidence_query`).

### 11-3. Issue Matcher (이슈 연결)
**2단계로 나눈다: 후보 검색은 코드, 판정은 LLM.**

1. **후보 검색 (결정적)**
   - 시간: 이슈 생성·발생 시각이 이상 구간 ±N시간 안에 있거나, 이슈가 아직 열려 있음
   - 서비스: 카탈로그 `services`와 이슈의 서비스·컴포넌트 필드가 일치
   - 키워드: Evidence의 에러 메시지 키워드와 이슈 제목·본문 매칭 (BM25)
   - 최대 후보 10개
2. **연관성 판정 (LLM)**
   - 입력: 이상 지표 요약, 근거, 후보 이슈들
   - 출력: `{issue_id, relation: related|possibly_related|unrelated, confidence, reasons[]}`
3. **출력 처리**
   - 일지에 "연관 이슈" 섹션으로 표시 (근거, 신뢰도 포함)
   - **이슈 트래커 코멘트는 담당자가 승인했을 때만 게시**한다. 오매칭 스팸을 막기 위해서다.
   - 같은 이슈에 같은 날 중복 코멘트를 남기지 않도록 멱등 키(`issue_id + journal_date + metric_key`)를 쓴다.
   - 이상은 있는데 관련 이슈가 없으면 "신규 이슈 등록 제안"을 낸다.

**이슈 코멘트 예시**
```
[운영 일지 2026-12-01] 관련 지표 이상 감지
- 지표: API 에러율 (order-api)
- 구간: 03:10 ~ 03:25 KST, 최대 2.4% (SLO 1.0%)
- 근거: 동일 서비스 5xx 증가, 03:05 v1.42.0 배포 직후 발생, Top 에러 "DB connection timeout"
- 연관 신뢰도: 높음 (0.85)
- 일지 링크: <url>
```

### 11-4. Drafter (일지·코멘트 초안)
- **1차부터 담당자 코멘트 초안을 생성한다 (shadow mode).**
  - 담당자는 백지에서 쓰지 않고 초안을 고친다. 바로 편해진다.
  - 초안과 최종본의 차이가 2차 학습·평가 데이터가 된다.
- 일지 템플릿
  1. 전체 요약 (상태, 주요 변화 3줄)
  2. 이상·주의 지표 상세 (수치표, 그래프, 해석, 근거, 연관 이슈)
  3. 정상 지표 요약표
  4. 배포·알람·이벤트 타임라인
  5. 담당자 코멘트 (초안 → 최종)
  6. 수집 품질 (실패 패널, 드리프트 경고)

### 11-5. 프롬프트·모델 관리
- 프롬프트는 버전을 매겨 파일로 관리한다 (`prompts/interpreter/v1.md`).
- 일지마다 `prompt_version`, `model`, `temperature`를 저장한다.
- 프롬프트를 바꾸면 반드시 golden set으로 회귀 평가를 돌린 뒤 배포한다 (16장).

---

## 12. 담당자 검토 UX와 피드백 수집

### 12-1. 검토 흐름
```
일지 초안 생성 → 담당자 알림 (Slack 등) → 검토 화면
  → [패널별] AI 해석 확인: 정확 / 부분 수정 / 틀림
  → [이슈] 연관 이슈 제안: 수락 / 거절 / 추가
  → [전체] 구조화 필드 입력 + 코멘트 수정
  → 승인 → 게시 (+ 승인된 이슈 코멘트 게시)
```

### 12-2. 구조화 입력 필드
| 필드 | 타입 | 예 |
|---|---|---|
| overall_status | enum | 정상 / 주의 / 이슈 / 장애 |
| cause_category | enum (다중) | 배포, 트래픽, 외부 의존, 인프라, 데이터, 배치, 원인 불명 |
| linked_issues | issue id 목록 | AI 제안 수락분 + 직접 추가분 |
| actions | 텍스트 목록 | 조치 사항, 후속 액션 |
| comment | 텍스트 | 자유 코멘트 (AI 초안에서 시작) |
| ai_feedback | 패널별 enum + 사유 | 정확 / 부분 수정 / 틀림 |

### 12-3. 왜 구조화가 중요한가
- 자유 텍스트만 있으면 2차 RAG에서 검색 필터를 걸기 어렵고, 품질도 측정할 수 없다.
- 상태와 원인 분류는 곧 **정답 라벨**이 되어 평가셋과 학습 데이터로 바로 쓰인다.

### 12-4. UI 구현 옵션
| 옵션 | 장점 | 단점 |
|---|---|---|
| Confluence/Notion 페이지 + 폼 | 도입이 빠름 | 구조화 데이터를 회수하기 번거로움 |
| Slack 메시지 + 모달 | 담당자 접근성이 좋음 | 긴 일지를 보기 불편 |
| **경량 웹앱 (권장)** | 구조화 저장, 차이 추적이 쉬움 | 개발 비용 |

권장: 경량 웹앱에서 검토하고, 확정본은 기존 게시처(Confluence 등)로 내보낸다.

---

## 13. 데이터 모델 (저장 스키마)

저장소는 **OpenSearch**를 그대로 재사용한다 (2차 벡터 검색까지 한 곳에서 처리).

| 인덱스 | 단위 | 주요 필드 | 보존 |
|---|---|---|---|
| `ops-journal-metrics` | 시계열 포인트 | 9-4 표준 테이블 | 180일 |
| `ops-journal-summary` | 날짜 × 지표 × 시리즈 | 10-1 Metric Summary + `pattern_vector` | 영구 |
| `ops-journal-entries` | 날짜(일지 1건) | 전체 상태, 요약, AI 초안, 최종본, 구조화 필드, 프롬프트·모델 버전 | 영구 |
| `ops-journal-issue-links` | 지표 × 이슈 | 제안, 신뢰도, 담당자 결정, 코멘트 게시 여부 | 영구 |
| `ops-journal-feedback` | 패널 해석 단위 | AI 해석, 담당자 판정, 수정본, 사유 | 영구 |

**`ops-journal-entries` 예시**
```json
{
  "journal_date": "2026-12-01",
  "window": {"from": "2026-11-30T09:00:00+09:00", "to": "2026-12-01T09:00:00+09:00"},
  "overall_status_ai": "anomaly",
  "overall_status_final": "이슈",
  "cause_category": ["배포"],
  "summary_ai": "...",
  "comment_ai_draft": "...",
  "comment_final": "...",
  "edit_distance": 0.34,
  "linked_issues": ["OPS-1234"],
  "actions": ["v1.42.0 롤백 완료", "DB 커넥션 풀 설정 재검토"],
  "reviewer": "user-id",
  "prompt_versions": {"interpreter": "v1", "drafter": "v1"},
  "model": "<model-id>",
  "dashboard_versions": {"abc123": 42},
  "collect_quality": {"failed_panels": [], "drift_warnings": []}
}
```

---

## 14. 2차: RAG와 코멘트 자동 작성

### 14-1. 목표
1차 흐름이 끝난 뒤, 담당자가 쓰던 코멘트를 AI가 과거 일지를 근거로 작성한다. 담당자는 승인 또는 수정만 한다.

### 14-2. 인덱싱
| 문서 유형 | 청크 단위 | 메타데이터 |
|---|---|---|
| 일지 지표 해석 | 날짜 × 지표 × 시리즈 | date, metric_key, service, status, cause_category, linked_issues |
| 담당자 코멘트 | 일지 1건 (길면 섹션 단위) | date, overall_status, cause_category |
| 포스트모템 | 섹션 단위 | service, incident_id, date |
| 런북 | 절차 단위 | service, alert_rule |

- 임베딩은 OpenSearch k-NN 필드에 저장하고, BM25와 **하이브리드 검색**을 한다.

### 14-3. 두 축의 검색
1. **텍스트 유사도**: 오늘의 해석과 근거 텍스트로 과거 코멘트와 포스트모템을 검색
2. **지표 패턴 유사도 (핵심)**
   - Metric Summary로 `pattern_vector`를 만든다. 예: 지표별 [delta_pct_vs_7d, zscore_max, breach_duration, status_code]를 고정 순서로 나열한 벡터
   - "오늘과 지표 모양이 비슷했던 과거 날짜"를 찾고, 그날 담당자가 남긴 판단과 조치를 참고한다.
   - 운영 일지에서는 텍스트보다 이 축이 더 잘 맞는 경우가 많다.
3. 메타데이터 필터: 서비스, 지표, 기간(최근 N개월 우선), 상태

### 14-4. 생성
- 입력: 오늘의 Metric Summary, 해석, 근거, 연관 이슈, 검색된 과거 사례(상위 K)
- 출력: 구조화 필드 제안(상태, 원인 분류, 조치)과 코멘트
- **참고한 과거 일지 링크를 반드시 출력에 포함**한다 (근거 추적).
- 근거가 약하면(유사 사례 없음) "유사 사례 없음, 신규 패턴"이라고 명시하고 단정하지 않는다.

### 14-5. 단계적 자율화
| 단계 | 조건 | 동작 |
|---|---|---|
| 2-a | 2차 시작 | AI가 코멘트 작성, 담당자가 전부 검토 |
| 2-b | 정상인 날 무수정 승인율 ≥ 90% (4주 연속) | 정상인 날은 자동 게시, 사후 확인 |
| 2-c | 이상인 날 무수정 승인율 ≥ 70% | 이상인 날도 초안 품질 기준으로 검토 간소화 |

언제든 정정률이 기준을 넘으면 이전 단계로 되돌린다.

---

## 15. 보안·운영·비용

### 15-1. 보안
- Grafana와 OpenSearch는 읽기 전용 자격 증명을 쓴다.
- **LLM으로 보내는 데이터는 마스킹한다.** 로그 근거에 들어 있는 개인정보(이메일, 전화번호, 카드번호, 토큰, IP 등)를 정규식과 사전 기반으로 가린 뒤 전송한다.
- 사내 데이터 반출 정책에 맞는 LLM 엔드포인트를 쓴다 (사내 게이트웨이, 리전 제한 등).
- 이슈 트래커 쓰기 권한은 코멘트 작성에 필요한 최소 범위만 준다.

### 15-2. 운영
| 항목 | 정책 |
|---|---|
| 스케줄 | 매일 09:15 KST (구간 종료 + 적재 지연 여유) |
| 수동 재실행 | 날짜를 지정해 재생성 (리플레이) 가능 |
| 모니터링 | 파이프라인 단계별 성공·실패, 소요 시간, 경로 C 패널 수, LLM 오류율 |
| 알림 | 일지 생성 실패, 수집 실패 패널이 N개 이상, 카탈로그 드리프트 |
| 장애 시 | LLM이 실패하면 수치표와 캡처만으로 일지 생성, "AI 해석 없음" 표시 |

### 15-3. 비용
- 추정식: (attention 이상 패널 수 × 상세 호출) + (normal 묶음 호출) + (이슈 판정 호출) + (초안 호출)
- 비용 절감 방법
  - 정상 패널은 묶어서 요약
  - 반복되는 시스템 프롬프트와 카탈로그 컨텍스트는 프롬프트 캐싱
  - 이슈 후보가 없으면 판정 호출 생략

---

## 16. 평가 체계

### 16-1. Golden Set
- 과거 30~50일치 일지에 정답 라벨을 붙인다: 전체 상태, 패널별 상태, 연결 이슈, 원인 분류, 핵심 코멘트 포인트.
- 평일, 주말, 배포일, 장애일, 이벤트일을 고르게 포함한다.

### 16-2. 평가 지표
| 대상 | 지표 |
|---|---|
| 수집·파싱 | Grafana 화면 대비 수치 일치율 |
| 상태 판정 | 패널별 정확도, 오탐률, 미탐률 |
| 해석 | 사실 오류율 (입력에 없는 수치나 사실을 쓴 비율), 담당자 "정확" 판정률 |
| 이슈 매칭 | 정밀도, 재현율 |
| 초안 | 무수정 승인율, 편집 거리, 담당자 작성 시간 |
| 2차 | 유사 사례 검색 적중률 (담당자가 참고했다고 표시한 비율) |

### 16-3. 회귀 평가
- 프롬프트, 모델, 카탈로그 규칙을 바꾸면 golden set 리플레이를 자동으로 돌린다.
- 기준 지표가 나빠지면 배포를 막는다.

---

## 17. 모듈 구성과 기술 스택

### 17-1. 디렉터리 구조 (제안)
```
ops-journal/
├── config/
│   ├── settings.yaml            # Grafana/OpenSearch URL, 시간 구간, 동시성, 스케줄
│   └── metric_catalog.yaml      # 지표 카탈로그
├── inventory/
│   ├── grafana_inventory.py     # 대시보드 크롤링, 경로 판정
│   └── validate_paths.py        # A/B vs C 값 대조
├── collector/
│   ├── grafana_client.py        # search, dashboard, ds/query, render, annotations
│   ├── variables.py             # 대시보드 변수 치환
│   ├── browser_export.py        # 경로 C (Playwright)
│   └── context_sources.py       # 배포, 알람, 캘린더
├── parser/
│   ├── frames.py                # data frame → DataFrame
│   ├── transforms.py            # 경로 B transformation 재현
│   ├── normalize.py             # 단위, 시리즈 정규화
│   └── schema.py                # pydantic 모델
├── analysis/
│   ├── summarize.py             # Metric Summary
│   └── status_rules.py          # 상태 판정
├── evidence/
│   └── opensearch_client.py     # 원본 로그 근거 조회
├── agents/
│   ├── interpreter.py
│   ├── issue_matcher.py
│   ├── drafter.py
│   └── guards.py                # 숫자 검증, 마스킹
├── prompts/                     # 버전 관리되는 프롬프트
├── review/                      # 검토 웹앱 (API + UI)
├── publish/
│   ├── renderer.py              # 일지 템플릿 렌더링
│   └── store.py                 # OpenSearch 저장
├── rag/                         # 2차: 인덱싱, 검색, 생성
├── eval/                        # golden set, 리플레이, 리포트
└── tests/                       # 응답 fixture 기반 단위 테스트
```

### 17-2. 기술 스택
| 영역 | 선택 |
|---|---|
| 언어 | Python 3.11+ |
| HTTP | httpx (async) |
| 데이터 처리 | pandas |
| 스키마 검증 | pydantic v2 |
| 브라우저 (경로 C) | Playwright |
| 스케줄러 | cron (초기) → Airflow (확장 시) |
| 저장소 | OpenSearch (메트릭, 요약, 일지, 벡터) |
| 원시 응답 보관 | 오브젝트 스토리지 |
| LLM | 사내 정책에 맞는 엔드포인트, JSON 출력 강제 |

### 17-3. 테스트 전략
- Grafana 응답 fixture(실제 응답을 익명화한 JSON)로 파서와 Transformation 재현을 단위 테스트한다.
- 경로 B는 같은 입력에 대한 경로 C CSV를 정답으로 둔 스냅샷 테스트를 만든다.
- LLM 단계는 golden set 리플레이로 평가한다.

---

## 18. 일정과 마일스톤

| 단계 | 기간 (예시) | 산출물 | 완료 기준 |
|---|---|---|---|
| **Phase 0** 기반 정리 | 1~2주 | 인벤토리 결과, 경로 판정 리포트, 지표 카탈로그, 경로 검증 리포트, 과거 일지 백필 | 일지 대상 패널 100% 카탈로그화, A·B 경로 수치 일치 |
| **Phase 1-a** 수집·요약 | 2주 | Collector, Parser, Summarizer, 수치표+캡처 일지 자동 생성 | 2주 연속 매일 생성, 수집 실패율 < 2% |
| **Phase 1-b** AI 해석·이슈 연결 | 2주 | Interpreter, Evidence, Issue Matcher, Drafter, 검토 UI | 담당자 실사용 시작, 피드백 수집 |
| **Phase 1 안정화** | 2~4주 | 프롬프트 개선, golden set 구축 | 해석 "정확" ≥ 80%, 이슈 매칭 정밀도 ≥ 80% |
| **Phase 2-a** RAG | 3주 | 인덱싱, 하이브리드 검색, 코멘트 생성 | 무수정 승인율 측정 시작 |
| **Phase 2-b/c** 자율화 | 지속 | 정상일 자동 게시 | 14-5 기준 충족 |

Phase 1-a만 끝나도 **AI 없이도 쓸모 있는 결과물**(수치표 + 캡처가 자동으로 정리된 일지)이 나온다. 초기 가치를 빨리 보여 줄 수 있다.

---

## 19. 리스크와 대응

| 리스크 | 영향 | 대응 |
|---|---|---|
| Transformation 때문에 API 값이 화면 값과 다름 | 일지 신뢰도 하락 | 경로 A/B/C 판정과 검증 (6장), 중장기로 Expressions 이관 |
| 대시보드 변경 (패널 id·쿼리 변경) | 수집 실패, 잘못된 값 | 드리프트 감지 (7-3), 대시보드 version 저장 |
| 경로 C(브라우저)가 Grafana 업그레이드 후 깨짐 | 일부 패널 수집 실패 | 경로 C 최소화, 실패 시 일지에 표시, 업그레이드 전 리허설 |
| LLM 환각 (없는 수치나 원인) | 잘못된 판단 유도 | 숫자 검증 가드, 원인은 "추정"으로 표시, 근거 필수 |
| 이슈 오매칭 스팸 | 이슈 트래커 신뢰도 하락 | 승인 후 게시, 멱등 키, 신뢰도 임계치 |
| 담당자가 구조화 입력을 생략 | 2차 데이터 부족 | 필수 필드 최소화(상태, 원인 분류), AI 사전 채움 |
| 로그의 개인정보가 LLM으로 유출 | 보안 사고 | 마스킹, 전송 전 검사, 사내 정책 엔드포인트 |
| 적재 지연으로 마지막 구간 데이터 누락 | 오탐 | 실행 시각 지연, 마지막 N분 결측은 no_data로 처리 |
| Grafana·OpenSearch 부하 | 운영 영향 | 동시성 제한, 비업무 시간대 실행, 기준선 결과 캐싱 |

---

## 20. 오픈 이슈 (결정 필요)

| # | 항목 | 선택지 | 영향 |
|---|---|---|---|
| 1 | Grafana 버전, Image Renderer 설치 여부 | 8.x 이상이어야 `/api/ds/query`와 Expressions가 안정적 | 수집 경로 |
| 2 | OpenSearch 데이터소스 플러그인 | 공식 `grafana-opensearch-datasource` / Elasticsearch 플러그인 / 기타 | 쿼리 모델 구조 |
| 3 | 가공 방식의 비중 | 쿼리 집계 / Expressions / Transformations (인벤토리로 확인) | 경로 B·C 작업량 |
| 4 | 이슈 트래커 | Jira / GitHub Issues / 사내 시스템 | Issue Matcher 연동 |
| 5 | 일지 게시 위치 | Confluence / Notion / Slack / 자체 웹 | Publish 모듈 |
| 6 | 일지 주기 | 일간 / 교대별 | 시간 구간 설정 |
| 7 | 대상 대시보드·패널 수 | - | 비용, 일정 |
| 8 | 사용할 LLM과 데이터 반출 정책 | - | 마스킹 범위, 엔드포인트 |
| 9 | 코드 저장소 | 이 리포지토리 / 별도 리포지토리 | 프로젝트 구조 |

---

## 부록 A. 주요 Grafana API 요약

| 목적 | Method & Path | 비고 |
|---|---|---|
| 대시보드 검색 | `GET /api/search?type=dash-db&tag={tag}` | |
| 대시보드 조회 | `GET /api/dashboards/uid/{uid}` | `dashboard.panels`, `templating`, `version` |
| 라이브러리 패널 | `GET /api/library-elements/{uid}` | libraryPanel 참조 시 |
| 데이터소스 조회 | `GET /api/datasources/uid/{uid}` | 타입 확인 |
| 쿼리 실행 | `POST /api/ds/query` | Expressions 포함 가능 |
| 패널 렌더링 | `GET /render/d-solo/{uid}/{slug}?panelId=..` | Image Renderer 필요 |
| annotation | `GET /api/annotations?from=..&to=..` | 배포 표시 등 |
| 알람 이력 | Alerting state history API | 버전별 경로 확인 필요 |

## 부록 B. 용어
| 용어 | 의미 |
|---|---|
| 가공 지표 | Grafana에서 쿼리 집계, Expressions, Transformations로 계산한 값 |
| 수집 경로 A/B/C | API 직접 / Transformation 코드 재현 / 헤드리스 브라우저 CSV |
| Metric Summary | 코드로 계산한 지표 요약. LLM의 입력 |
| 기준선 (baseline) | 비교 대상 구간 (지난주 같은 요일, 최근 7일 중앙값) |
| shadow mode | AI가 초안을 만들지만 최종 판단은 사람이 하는 운영 방식 |
| golden set | 정답 라벨이 붙은 과거 일지 평가셋 |
| 드리프트 | 카탈로그 정의와 실제 대시보드가 어긋나는 상태 |
