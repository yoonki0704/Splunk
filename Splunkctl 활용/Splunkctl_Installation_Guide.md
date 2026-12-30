# splunkctl 설치 및 연결 가이드

Mac에 splunkctl을 설치하고, AWS EC2에서 실행 중인 Splunk Enterprise에 SSH 터널로 연결하는 절차입니다.

확인한 환경 (2026-12-30): splunkctl v0.1.2, macOS(Apple Silicon, zsh), Splunk Enterprise 10.2.8 단일 인스턴스, Amazon Linux 2023

[← 문서 목록으로](README.md)

---

## 0. 준비할 것

| 항목 | 표기 | 메모 |
|---|---|---|
| EC2 공인 IP | `<EC2_IP>` | Elastic IP가 아니면 인스턴스를 중지했다 시작할 때 바뀝니다 |
| SSH 키 파일 | `<키파일>.pem` | |
| EC2 로그인 계정 | `ec2-user` | Amazon Linux 기본값. Ubuntu는 `ubuntu` |
| Splunk 관리자 계정 | | 계정과 토큰을 만들 때 필요 |
| Splunk 설치 경로 | `/opt/splunk` | 기본값 |

**보안 그룹 인바운드 규칙**

| 포트 | 권장 설정 |
|---|---|
| 22 (SSH) | 내 IP만 허용 |
| 8089 (관리 API) | 열지 않음 |
| 8000 (Splunk Web) | 열지 않음 (터널로 접속) |

---

## 1. splunkctl 설치 (Mac)

[Releases](https://github.com/splunk/splunkctl/releases)에서 Mac에 맞는 파일을 받습니다. `uname -m`으로 확인할 수 있습니다.

| `uname -m` 결과 | 파일 |
|---|---|
| `arm64` (Apple Silicon) | `splunkctl_<버전>_darwin_arm64.tar.gz` |
| `x86_64` (Intel) | `splunkctl_<버전>_darwin_amd64.tar.gz` |

```bash
cd /tmp
curl -LO https://github.com/splunk/splunkctl/releases/download/v0.1.2/splunkctl_0.1.2_darwin_arm64.tar.gz
mkdir splunkctl_pkg && tar -xzf splunkctl_0.1.2_darwin_arm64.tar.gz -C splunkctl_pkg

mkdir -p ~/.local/bin
mv splunkctl_pkg/splunkctl ~/.local/bin/
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.zshrc && source ~/.zshrc

splunkctl version
```

- `could not read config file` 경고는 무시해도 됩니다. 이 가이드는 설정 파일을 쓰지 않습니다. 없애려면 빈 파일을 만드세요: `mkdir -p ~/.splunkctl && touch ~/.splunkctl/config.yaml`
- 브라우저로 받은 파일에서 "확인되지 않은 개발자" 경고가 나오면 `xattr -d com.apple.quarantine ~/.local/bin/splunkctl`을 실행하세요.

---

## 2. SSH 터널 설정 (Mac)

**2-1. 키 파일을 `.ssh` 폴더에 두고 권한을 제한합니다.**

```bash
cp <키파일 경로>/<키파일>.pem ~/.ssh/
chmod 400 ~/.ssh/<키파일>.pem
```

**2-2. `~/.ssh/config` 끝에 추가합니다.**

`~/.ssh`는 숨김 폴더라 Finder에 보이지 않습니다. 기존 파일이 있으면 먼저 백업하세요: `cp ~/.ssh/config ~/.ssh/config.bak`

```
Host splunk-ec2
    HostName <EC2_IP>
    User ec2-user
    IdentityFile ~/.ssh/<키파일>.pem
    LocalForward 8089 localhost:8089
    LocalForward 8000 localhost:8000
    ServerAliveInterval 60
```

**2-3. 터널을 엽니다.**

| 목적 | 명령 |
|---|---|
| 터널 열기 (창을 계속 열어둠) | `ssh -N splunk-ec2` |
| 서버에 들어가서 작업 | `ssh -o ClearAllForwardings=yes splunk-ec2` |

- `ssh -N`은 아무것도 출력하지 않고 멈춰 있는 것이 정상입니다.
- 그냥 `ssh splunk-ec2`로 접속해도 터널이 함께 열립니다. 이 상태에서 `ssh -N`을 또 실행하면 포트가 겹치므로, 서버 작업은 두 번째 명령을 쓰세요.

---

## 3. Splunk 상태 확인 (EC2)

```bash
sudo -u splunk /opt/splunk/bin/splunk version
sudo -u splunk /opt/splunk/bin/splunk status
df -h /opt/splunk
```

디스크 여유 공간이 5,000MB(`minFreeSpace` 기본값)보다 적으면 검색이 실행되지 않습니다.

---

## 4. 계정과 토큰 만들기 (Splunk Web)

터널을 연 상태에서 `http://localhost:8000`에 관리자로 로그인합니다.

1. **Settings → Tokens → Token Settings**에서 *Enable Token Authentication*을 켭니다.
2. **Settings → Users → New User**에서 전용 계정을 만듭니다.

   | 계정 (예시) | 역할 | 용도 |
   |---|---|---|
   | `svc_splunkctl_ro` | `power` | 조회, 검색, AI 에이전트 |
   | `svc_splunkctl_admin` | `admin` | 설정 변경 |

3. **Settings → Tokens → New Token**에서 계정별로 토큰을 만듭니다.
   - *Audience*: `splunkctl`
   - *Expiration*: 조회용 `+30d`, 관리용 `+7d` 권장
4. 토큰 값은 **만든 직후에만** 보입니다. 다음 단계에서 저장이 끝날 때까지 화면을 닫지 마세요.

---

## 5. 토큰을 키체인에 저장 (Mac)

한 줄씩 실행하고, 프롬프트가 나오면 토큰을 붙여넣은 뒤 Enter를 누릅니다. 입력값은 화면과 셸 히스토리에 남지 않습니다.

```bash
read -rs "T?조회용 토큰: "; security add-generic-password -U -a "$USER" -s splunkctl-ro -w "$T"; unset T
```

```bash
read -rs "T?관리용 토큰: "; security add-generic-password -U -a "$USER" -s splunkctl-admin -w "$T"; unset T
```

> zsh 기준입니다. bash에서는 `read -rs "T?조회용 토큰: "` 대신 `read -rsp "조회용 토큰: " T`를 쓰세요.

토큰이 온전히 저장됐는지 **글자 수**로 확인합니다. 128보다 커야 합니다.

```bash
security find-generic-password -s splunkctl-ro -w | tr -d '\n' | wc -c
security find-generic-password -s splunkctl-admin -w | tr -d '\n' | wc -c
```

> **`security add-generic-password ... -w`의 입력 프롬프트에 토큰을 직접 붙여넣지 마세요.** 128자까지만 저장되어 토큰이 잘리고, 401 에러가 납니다.

`splunkctl config set token`은 토큰을 `~/.splunkctl/config.yaml`에 평문으로 저장하므로 쓰지 않습니다.

---

## 6. 래퍼 명령 만들기 (Mac)

매번 주소와 토큰을 입력하지 않도록 용도별 명령을 만듭니다. 통째로 붙여넣으세요.

```bash
cat > ~/.local/bin/sctl <<'EOF'
#!/bin/sh
export SPLUNKCTL_HOST="${SPLUNKCTL_HOST:-https://localhost:8089}"
SPLUNKCTL_TOKEN="$(security find-generic-password -s splunkctl-ro -w)" || exit 1
export SPLUNKCTL_TOKEN
exec splunkctl --insecure --read-only "$@"
EOF

cat > ~/.local/bin/sctl-search <<'EOF'
#!/bin/sh
export SPLUNKCTL_HOST="${SPLUNKCTL_HOST:-https://localhost:8089}"
SPLUNKCTL_TOKEN="$(security find-generic-password -s splunkctl-ro -w)" || exit 1
export SPLUNKCTL_TOKEN
exec splunkctl --insecure search "$@"
EOF

cat > ~/.local/bin/sctl-admin <<'EOF'
#!/bin/sh
export SPLUNKCTL_HOST="${SPLUNKCTL_HOST:-https://localhost:8089}"
SPLUNKCTL_TOKEN="$(security find-generic-password -s splunkctl-admin -w)" || exit 1
export SPLUNKCTL_TOKEN
exec splunkctl --insecure "$@"
EOF

chmod 700 ~/.local/bin/sctl ~/.local/bin/sctl-search ~/.local/bin/sctl-admin
```

| 명령 | 계정 | 용도 |
|---|---|---|
| `sctl` | 조회용 | 목록과 설정 조회. 변경과 검색은 차단 |
| `sctl-search` | 조회용 | SPL 검색 |
| `sctl-admin` | 관리용 | 설정 변경 |

---

## 7. 연결 테스트

터널을 열어둔 상태에서 새 터미널 창에서 실행합니다.

```bash
sctl whoami -o json
sctl server info -o json
sctl-search '| makeresults | eval message="연결 성공"' -o json
sctl-admin whoami -o json
```

- 키체인 접근 허용을 묻는 창이 나오면 허용하세요.
- 검색할 때 `Continue? [y/N]`이 나오면 `y`를 입력하세요.

여기까지 되면 연결이 끝난 것입니다. 다음은 [사용 가이드](Splunkctl_Usage_Guide.md)를 보세요.

---

## 8. 문제 해결

실제로 겪은 문제 위주로 정리했습니다.

| 증상 | 원인 | 해결 |
|---|---|---|
| `AUTH_ERROR` 401 | 토큰이 잘려서 저장됐거나 만료됨, 토큰 인증이 꺼져 있음 | 5장의 글자 수 확인 후 다시 저장. 만료됐다면 새로 발급 |
| `AUTH_ERROR` 403 | 계정에 필요한 권한(capability)이 없음 | 에러 메시지의 capability 확인. [사용 가이드 4장](Splunkctl_Usage_Guide.md#4-상태-점검) 참고 |
| `READ_ONLY` | `sctl`로 검색이나 변경을 시도함 | 검색은 `sctl-search`, 변경은 `sctl-admin` 사용 |
| `CONFIRMATION_REQUIRED` | 비대화형 환경에서 승인 없이 검색이나 변경을 시도함 | 내용을 확인한 뒤 `--yes` 추가 |
| 503 `minimum free disk space` | EC2 디스크 여유 공간 부족 | 디스크 정리 또는 EBS 볼륨 확장 |
| `connection reset by peer` | 터널은 열려 있지만 Splunk가 실행 중이 아님 | EC2에서 Splunk 상태 확인 후 시작 |
| `connection refused` | 터널이 닫힘 | `ssh -N splunk-ec2` 실행 |
| SSH `Operation timed out` | EC2 IP가 바뀌었거나 보안 그룹에서 막힘 | `~/.ssh/config`의 `HostName`과 22번 포트 규칙 확인 |
| `Address already in use` | 터널이 이미 열려 있음 | 기존 창을 그대로 사용 |
| `UNPROTECTED PRIVATE KEY FILE` | 키 파일 권한이 너무 열려 있음 | `chmod 400 ~/.ssh/<키파일>.pem` |
| `index=_internal` 결과가 `[]` | 조회 계정에 내부 인덱스 검색 권한이 없음 | `sctl-admin search`로 비교 |
| 특정 명령만 `NOT_FOUND` | 해당 Splunk 버전에 API가 없을 수 있음 | 다른 명령이 정상인지 확인 |

**EBS 볼륨을 늘렸다면**

- 인스턴스를 재시작하면 Splunk가 꺼져 있을 수 있습니다. `splunk status`로 확인하세요.
- 공인 IP가 바뀔 수 있습니다. Elastic IP를 연결하면 고정됩니다.
- `df -h`의 크기가 그대로라면 파일시스템도 확장해야 합니다: [AWS 문서](https://docs.aws.amazon.com/ebs/latest/userguide/recognize-expanded-volume-linux.html)
- `minFreeSpace` 값을 낮추거나 `/opt/splunk/var/lib/splunk` 아래 파일을 직접 지워서 해결하지 마세요.

---

## 9. 보안 체크리스트

- [ ] 8089 포트를 인터넷에 열지 않았다
- [ ] SSH(22)는 내 IP만 허용했다
- [ ] 조회용과 관리용 계정을 나눴다
- [ ] 토큰에 만료일을 설정했다
- [ ] 토큰을 스크립트, 설정 파일, 채팅, Git에 넣지 않았다
- [ ] `--insecure`를 `localhost` 터널에만 쓴다

> `--insecure`는 TLS 인증서 검증을 끄는 옵션입니다. Splunk 기본 자체 서명 인증서 때문에 필요하며, 이 구성에서는 SSH가 통신 구간을 암호화하고 서버를 확인합니다. SAN에 `localhost`가 포함된 신뢰할 수 있는 인증서를 Splunk 관리 포트에 적용하면 뺄 수 있습니다.
