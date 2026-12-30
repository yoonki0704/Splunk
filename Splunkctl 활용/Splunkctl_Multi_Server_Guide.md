# splunkctl 여러 서버 연동 가이드

splunkctl에는 여러 서버를 등록해 두고 전환하는 기능이 없습니다(v0.1.2 기준). 서버마다 터널 포트와 토큰을 따로 두고, 래퍼 명령에서 서버 이름을 고르는 방식으로 구성합니다.

> 래퍼 스크립트는 가짜 명령으로 서버별 주소와 토큰 선택을 확인했습니다. 실제 서버 2대 이상에 연결해 시험하지는 않았습니다.

[← 문서 목록으로](README.md)

---

## 1. 무엇을 연결할지 정하기

| 구성 | 연결 대상 |
|---|---|
| 서로 독립된 서버 (테스트용, 운영용 등) | 서버마다 각각 연결 |
| 하나의 분산 구성 (서치헤드 + 인덱서) | 검색은 서치헤드 1대만 연결. 인덱서와 클러스터 매니저는 개별 점검이 필요할 때 추가 |

이 문서는 기존 서버를 `test`, 새 서버를 `prod`로 부릅니다.

| 서버 | Mac의 API 포트 | Mac의 Web 포트 | 키체인 이름 |
|---|---|---|---|
| `test` | 8089 | 8000 | `splunkctl-ro`, `splunkctl-admin` |
| `prod` | 18089 | 18000 | `splunkctl-prod-ro`, `splunkctl-prod-admin` |

---

## 2. SSH 터널 추가

`~/.ssh/config` 끝에 추가합니다. Mac 쪽 포트가 다른 서버와 겹치지 않아야 합니다.

```
Host splunk-prod
    HostName <새 서버 IP>
    User ec2-user
    IdentityFile ~/.ssh/<키파일>.pem
    LocalForward 18089 localhost:8089
    LocalForward 18000 localhost:8000
    ServerAliveInterval 60
```

터널은 서버마다 창을 하나씩 열어둡니다.

```bash
ssh -N splunk-prod
```

---

## 3. 토큰 저장

새 서버의 Splunk Web(`http://localhost:18000`)에서 계정과 토큰을 만듭니다. 방법은 [설치 및 연결 가이드 4장](Splunkctl_Installation_Guide.md#4-계정과-토큰-만들기-splunk-web)과 같습니다.

한 줄씩 실행하세요.

```bash
read -rs "T?조회용 토큰: "; security add-generic-password -U -a "$USER" -s splunkctl-prod-ro -w "$T"; unset T
```

```bash
read -rs "T?관리용 토큰: "; security add-generic-password -U -a "$USER" -s splunkctl-prod-admin -w "$T"; unset T
```

> 운영 서버는 조회용 토큰만 저장해서 시작하는 것을 권장합니다. 관리용 토큰이 없으면 `admin` 모드가 실행되지 않습니다.

---

## 4. 서버를 고르는 명령 만들기

```bash
cat > ~/.local/bin/sctl-on <<'EOF'
#!/bin/sh
# 사용법: sctl-on <서버> <ro|search|admin> <명령...>
[ $# -ge 3 ] || { echo "사용법: sctl-on <서버> <ro|search|admin> <명령...>" >&2; exit 2; }
server=$1; mode=$2; shift 2

case "$server" in
  test) port=8089;  key=splunkctl ;;
  prod) port=18089; key=splunkctl-prod ;;
  *) echo "등록되지 않은 서버: $server" >&2; exit 2 ;;
esac

case "$mode" in
  ro)     account=ro;    set -- --read-only "$@" ;;
  search) account=ro;    set -- search "$@" ;;
  admin)  account=admin ;;
  *) echo "ro, search, admin 중 하나를 쓰세요: $mode" >&2; exit 2 ;;
esac

export SPLUNKCTL_HOST="https://localhost:$port"
SPLUNKCTL_TOKEN="$(security find-generic-password -s "$key-$account" -w)" || exit 1
export SPLUNKCTL_TOKEN
echo "[$server/$mode]" >&2
exec splunkctl --insecure "$@"
EOF
chmod 700 ~/.local/bin/sctl-on
```

서버를 추가할 때는 2장과 3장을 반복하고, `prod)` 아래에 한 줄을 추가합니다.

---

## 5. 사용 예시

```bash
sctl-on prod ro server info -o json
sctl-on prod search 'index=main earliest=-15m | stats count by sourcetype'
sctl-on test admin index edit <인덱스> --param frozenTimePeriodInSecs=1209600
```

**모든 서버의 버전과 상태 확인**

```bash
for s in test prod; do
  sctl-on $s ro server info -o json | jq -r '.[0] | [.serverName, .version, .health_info] | @tsv'
done
```

**두 서버의 설정 비교**

```bash
for s in test prod; do
  sctl-on $s ro index list -o json | jq -r '.[] | [.name, .frozenTimePeriodInSecs, .maxTotalDataSizeMB] | @tsv' | sort > /tmp/indexes_$s.txt
done
diff /tmp/indexes_test.txt /tmp/indexes_prod.txt
```

---

## 6. 주의할 점

- 실행할 때마다 `[서버/모드]`가 표시됩니다. 변경하기 전에 대상 서버가 맞는지 확인하세요.
- AI에게는 서버 이름을 분명히 말하세요. 예: "prod 서버 상태를 점검해줘"
- AI Skill을 쓴다면 `sctl-on`의 사용법과 서버 목록을 Skill에 추가하고, 서버 이름이 없으면 먼저 물어보도록 지시하세요.
- 같은 VPC에 서버가 많다면 접속용 서버(Bastion) 1대를 거쳐 터널 하나로 묶을 수 있습니다. 이때는 `LocalForward 18089 <내부 IP>:8089`처럼 씁니다.
