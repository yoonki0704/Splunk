# splunkctl 사용 가이드

[설치 및 연결 가이드](Splunkctl_Installation_Guide.md)에서 만든 `sctl`, `sctl-search`, `sctl-admin` 명령을 기준으로 설명합니다.

[← 문서 목록으로](README.md)

---

## 1. 기본 사용법

명령 형식은 `<대상> <동작>`입니다.

```bash
sctl index list                 # 인덱스 목록
splunkctl index --help          # 대상별 동작 확인
splunkctl schema --groups       # 명령 그룹 목록
splunkctl schema --compact      # 전체 명령 목록 (JSON)
```

**출력은 JSON으로 받아 `jq`로 추리는 것이 편합니다.** 표 출력은 모든 설정값을 한 줄에 보여줘서 읽기 어렵고, 열을 고르는 옵션이 없습니다.

```bash
sctl app display -o json | jq -r '.[] | [.name, .version, .disabled] | @tsv'
```

**인덱스를 보기 쉽게 출력하는 명령**

```bash
cat > ~/.local/bin/sctl-indexes <<'EOF'
#!/bin/sh
sctl index list -o json "$@" | jq -r '["NAME","EVENTS","SIZE_MB","MAX_MB","KEEP_DAYS","LATEST_EVENT"], (.[] | [.name, .totalEventCount, .currentDBSizeMB, .maxTotalDataSizeMB, ((.frozenTimePeriodInSecs|tonumber)/86400|floor), (if (.maxTime // "") == "" then "-" else .maxTime end)]) | @tsv' | column -t
EOF
chmod 700 ~/.local/bin/sctl-indexes
sctl-indexes
```

> **조회 계정으로 보면 내부 인덱스(`_internal`, `_audit` 등)가 0건에 비활성화로 표시될 수 있습니다.** 권한이 없어서 그렇게 보이는 것이며 실제 상태가 아닙니다. 정확한 값은 `sctl-admin --read-only index list -o json`으로 확인하세요.

---

## 2. 검색

```bash
# 기본 검색
sctl-search 'index=* earliest=-24h | stats count by index, sourcetype'

# 결과 개수 조정 (기본 100, 최대 50000)
sctl-search 'index=main earliest=-1h' --maxout 500 -o json

# 오래 걸리는 검색: 작업 ID만 먼저 받고 나중에 확인
sctl-search 'index=main earliest=-7d | stats count by host' --detach
sctl jobs show <작업 ID>

# 특정 앱의 룩업이나 매크로 사용
sctl-search '| inputlookup my_lookup' --app my_app -o json
```

- 검색할 때마다 확인을 묻습니다. 단순 조회라면 끝에 `--yes`를 붙여 생략할 수 있습니다.
- 검색어에 `collect`, `outputlookup`, `delete`, `sendemail`이 있으면 검색으로도 데이터가 바뀌거나 메일이 나갈 수 있습니다. splunkctl은 검색어 내용을 검사하지 않습니다.
- 내부 인덱스 검색에는 권한이 필요합니다. `power` 역할로는 `[]`가 나올 수 있습니다.

---

## 3. 생성, 변경, 삭제

테스트용 인덱스로 전체 과정을 연습하는 예시입니다.

> 명령과 옵션은 v0.1.2 도움말로 확인했으며, 이 순서 전체를 서버에서 실행해 보지는 않았습니다. 테스트 환경에서 먼저 확인하세요.

```bash
# 인덱스 생성 (보존 7일)
sctl-admin index add splunkctl_test --param maxTotalDataSizeMB=1024 --param frozenTimePeriodInSecs=604800

# 샘플 이벤트 20건 넣기
sctl-admin search '| makeresults count=20 | eval level=if(random()%4==0,"ERROR","INFO") | collect index=splunkctl_test'

# 확인
sctl-search 'index=splunkctl_test | stats count by level'

# 보존 기간을 14일로 변경
sctl-admin index edit splunkctl_test --param frozenTimePeriodInSecs=1209600

# 저장된 검색 생성과 실행
sctl-admin saved-search add "splunkctl test" --search 'index=splunkctl_test | stats count by level'
sctl-admin saved-search dispatch "splunkctl test"
```

안전장치 확인: 아래 명령은 `READ_ONLY` 에러로 막혀야 정상입니다.

```bash
sctl index disable splunkctl_test
```

정리합니다. **인덱스 삭제는 되돌릴 수 없으니 이름을 꼭 확인하세요.**

```bash
sctl-admin saved-search remove "splunkctl test"
sctl-admin index remove splunkctl_test
```

사용할 수 있는 `--param` 값은 `--describe`로 확인합니다.

```bash
sctl-admin index add --describe
```

---

## 4. 상태 점검

상태 점검 항목 대부분은 `power` 역할로 볼 수 없습니다. 관리 계정에 `--read-only`를 붙이면 변경을 막은 채 조회할 수 있습니다.

| 점검 항목 | 필요한 capability |
|---|---|
| 전체 상태 (`server health`) | `list_health` |
| 큐, 인덱서 (`introspection`) | `list_introspection` |
| 라이선스 풀, 메시지 (`license`) | `license_read` |
| 설정 파일 (`conf get server`) | `list_settings` |

> 점검을 자주 한다면 `power`를 상속하고 위 capability와 내부 인덱스 검색 권한만 추가한 전용 역할을 만드는 방법도 있습니다. 이 구성은 아직 시험하지 않았습니다.

**전체 상태와 원인**

```bash
sctl-admin --read-only server health -o json | jq -r '.[0].health'

# red, yellow인 이유
sctl-admin --read-only raw get /services/server/health/splunkd/details -o json \
  | jq -r '.. | objects | select(has("reasons")) | .reasons | .. | objects | select(has("reason")) | .reason'
```

**경고 메시지**

```bash
sctl-admin --read-only server messages -o json | jq -r '.[] | [.severity, .timeCreated_iso, .message] | @tsv'
```

**디스크 여유 공간 (MB)**

```bash
sctl-admin --read-only raw get /services/server/status/partitions-space -o json \
  | jq -c '.. | objects | select(has("mount_point")) | {mount_point, capacity, free}'
```

**CPU와 메모리**

```bash
sctl-admin --read-only raw get /services/server/status/resource-usage/hostwide -o json \
  | jq -c '.. | objects | select(has("mem")) | {mem, mem_used, cpu_idle_pct}'
```

**수집 상태와 라이선스**

```bash
sctl-admin --read-only introspection indexer -o json | jq -c '.[0] | {status, reason}'
sctl-admin --read-only license pools -o json | jq -r '.[] | [.name, .used_bytes, .effective_quota] | @tsv'
```

**예약 검색이 밀리거나 건너뛴 이유**

```bash
sctl-admin search 'index=_internal sourcetype=scheduler earliest=-4h status IN (continued, skipped) | stats count by status, reason' -o json
```

---

## 5. 점검 결과 해석 예시

테스트 환경에서 실제로 나온 결과와 판단입니다.

| 결과 | 원인 | 판단 |
|---|---|---|
| 상태 `red`, 예약 검색 지연 57% | 디스크 부족 해소 후 재시작하면서 검색이 몰려 동시 실행 한도 초과 | 최근 24시간 기준 지표라 새 지연이 없으면 점차 해소됨 |
| `Out of search disk space` | 디스크 여유 공간이 5,000MB 미만 | 볼륨 확장으로 해결 |
| 스크립트 `exit status: 1` | Splunk 시작 직후 KV Store가 준비되기 전에 실행됨 | 이후 반복되지 않으면 조치 불필요 |
| 권장 사양 미달 경고 | Enterprise Security 권장보다 낮은 사양 | 테스트용은 가능하나, 예약 검색이 몰리는 정각에 지연될 수 있음 |
| 파일 무결성 경고 | 설치 파일이 원본과 다름 | 직접 바꾼 파일인지 확인 |

**예약 검색의 동시 실행 한도**는 기본 설정에서 이렇게 계산됩니다. 4 vCPU 서버라면 5개입니다.

```
전체 동시 검색 = base_max_searches(6) + CPU 수 × max_searches_per_cpu(1)
예약 검색      = 전체 × max_searches_perc(50%)
```

---

## 6. 스크립트에서 사용하기

- 항상 `-o json`을 붙이고 표 출력은 파싱하지 마세요.
- 요청 제한 시간은 기본 30초입니다. `--timeout 60`처럼 늘릴 수 있습니다.
- `--yes`는 내용이 고정된 명령에만 쓰세요.
- 이 Mac의 터널을 쓰는 구성이므로 스크립트가 실행될 때 터널이 열려 있어야 합니다. GitHub Actions 같은 외부 CI에는 별도 접속 경로가 필요합니다.

| 종료 코드 | 의미 |
|---|---|
| `0` | 성공 |
| `1` | 일반 오류, 사용법 오류, `READ_ONLY` |
| `3` | 대상 없음 (404) |
| `4` | 인증 또는 권한 오류 (401, 403) |
| `5` | 연결 오류 |
