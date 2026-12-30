# splunkctl 활용 가이드

[splunkctl](https://github.com/splunk/splunkctl)은 Splunk를 REST API로 조작하는 명령줄 도구(CLI)입니다. 사람도 쓸 수 있지만, 처음부터 AI 에이전트, CI 파이프라인, 정기 실행 스크립트처럼 **사람이 아닌 호출자**를 위해 만들어졌습니다.

예를 들어 아래 호출을

```bash
curl -k -H "Authorization: Bearer ..." "https://<host>:8089/services/data/indexes?output_mode=json"
```

이 한 줄로 바꿔 줍니다.

```bash
splunkctl index list
```

> **주의:** splunkctl은 실험적(experimental) 프로젝트이며 Splunk 기술지원 계약의 대상이 아닙니다. 공식 테스트 버전은 Splunk 10.6.0.0과 10.6.2.0입니다. 운영 환경에 쓰기 전에 테스트 환경에서 먼저 확인하세요.

---

## 문서 목록

처음이라면 위에서부터 순서대로 보세요.

| 문서 | 내용 |
|---|---|
| [설치 및 연결 가이드](Splunkctl_Installation_Guide.md) | Mac에 설치하고 AWS EC2의 Splunk에 SSH 터널로 안전하게 연결, 문제 해결 |
| [사용 가이드](Splunkctl_Usage_Guide.md) | 조회, 검색, 변경 명령 예시와 상태 점검 방법 |
| [AI 에이전트 연동 가이드](Splunkctl_AI_Agent_Guide.md) | Cursor, Claude Code, Codex에서 자연어로 Splunk 다루기 |
| [여러 서버 연동 가이드](Splunkctl_Multi_Server_Guide.md) | Splunk 여러 대를 이름으로 골라서 사용하기 |

**확인한 환경** (2026-12-30): splunkctl v0.1.2, macOS(Apple Silicon), Splunk Enterprise 10.2.8 단일 인스턴스, Amazon Linux 2023

---

## 전체 구성

```
Mac                                              AWS EC2
┌──────────────────────────────┐                ┌──────────────────────┐
│ 사람 / AI 에이전트 / 스크립트   │                │ Splunk Enterprise    │
│        │                     │                │                      │
│ sctl, sctl-search, sctl-admin│                │                      │
│        │                     │                │                      │
│ localhost:8089 ──────────────┼── SSH(22) ────▶│ localhost:8089 (API) │
└──────────────────────────────┘                └──────────────────────┘
```

- 관리 포트(8089)를 인터넷에 열지 않습니다.
- 토큰은 macOS 키체인에만 저장합니다.
- 조회용 계정과 관리용 계정을 나눕니다.

---

## 핵심 특징

**1. Splunk 서버에 설치할 것이 없습니다**

REST API만 쓰기 때문에 노트북, CI 러너, 컨테이너 어디서든 단일 바이너리(Go)로 실행됩니다. Linux, macOS, Windows를 지원합니다.

**2. 명령어가 REST API 정의에서 자동 생성됩니다**

몇 개만 골라 손으로 만든 도구가 아니라서 범위가 넓습니다. 검색, 인덱스, 사용자, 앱, 저장된 검색, 룩업, KV Store, HEC, 인덱서/서치헤드 클러스터까지 다룹니다.

**3. 조회와 변경을 엄격하게 구분합니다**

| 구분 | 동작 |
|---|---|
| 조회 (GET 요청) | 확인 없이 바로 실행 |
| 변경 (POST, DELETE 등) | 사람이 승인해야 실행. 비대화형 환경에서는 `CONFIRMATION_REQUIRED` 에러로 멈춤 |
| `--yes` | 해당 실행 1회만 승인 |
| `--read-only` | 모든 변경 차단. `--yes`보다 우선 |

> **검색도 "변경"으로 취급됩니다.** 검색은 Splunk에 검색 작업을 만드는 POST 요청이라, `--read-only`를 붙이면 차단되고 붙이지 않으면 승인이 필요합니다.

**4. AI와 스크립트가 쓰기 쉬운 출력을 냅니다**

- 터미널에서는 표(table), 파이프나 CI에서는 자동으로 JSON을 출력합니다.
- 에러는 stderr로 `{"error": "...", "code": "NOT_FOUND"}` 같은 JSON 형태로 나옵니다.
- `splunkctl schema --compact`로 전체 명령 목록을 JSON으로 받을 수 있어, AI가 쓸 수 있는 명령을 스스로 파악합니다.

**5. 권한은 Splunk가 판단합니다**

splunkctl은 별도의 권한 관리를 하지 않습니다. 토큰 주인의 Splunk 권한이 그대로 적용됩니다.

---

## 활용 분야

- **AI 운영 보조:** 자연어로 상태 점검, 원인 분석을 맡기고 변경은 사람이 승인
- **정기 점검:** 디스크, 라이선스, 인덱스, 예약 검색 상태를 JSON으로 수집
- **CI/CD:** 인덱스, 저장된 검색 같은 설정을 배포 과정에서 생성하고 검증
- **환경 비교:** 개발, 검증, 운영 서버에 같은 명령을 실행해 설정 차이 확인

---

## 참고 자료

- [splunkctl 공식 저장소](https://github.com/splunk/splunkctl)
- [공식 데모 시나리오 (DEMO.md)](https://github.com/splunk/splunkctl/blob/main/DEMO.md)
