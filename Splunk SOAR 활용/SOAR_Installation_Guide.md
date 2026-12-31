# SOAR 설치 가이드

[← 문서 목록으로](README.md)

## 1. 준비

**설치 파일:** [다운로드 페이지](https://www.splunk.com/en_us/download/soar-free-trial.html)에서 SOAR 8.8.1의 `el9`용 `unpriv` 파일(약 3GB)을 받습니다. 시험한 파일은 `splunk_soar-unpriv-8.8.1.2-5e64ea7c-el9-x86_64.tgz`입니다.

> **운영 적용 전 확인:** Splunk는 [NGINX 취약점 공지](https://advisory.splunk.com/advisories/SVD-2026-1112)에서 SOAR 8.9.0 이상을 권합니다. 운영에 쓸 버전은 Splunk 담당자에게 확인하세요.

| 항목 | 조건 |
|---|---|
| ES | 직접 설치한 ES 8.7은 SOAR 7.0.0 이상과 [pairing 가능](https://help.splunk.com/en/splunk-enterprise-security-8/release-notes-and-resources/8.7/splunk-enterprise-security-release-notes/compatibility-and-regional-availability). 버전을 똑같이 맞출 필요는 없음 |
| 라이선스 | Community 라이선스로는 pairing 불가 |
| 서버 | ES와 별도 서버, 8 vCPU, 32GB. 디스크는 평가용 500GB, 운영용 500GiB × 3 |
| OS | [RHEL 9.7 이상](https://help.splunk.com/en/splunk-soar/soar-on-premises/install-and-upgrade-soar-on-premises/8.8.0/system-requirements/general-system-requirements) |
| 방화벽 | ES → SOAR 8443, SOAR → ES 8089, 분석가 PC → ES 8000과 SOAR 8443 |

AWS 보안 그룹은 `0.0.0.0/0`으로 열지 말고 내 IP와 상대 서버의 보안 그룹만 허용하세요.

---

## 2. AWS 테스트 설치 (RHEL 9.8)

**2-1. 필수 패키지 (root)**

```bash
sudo -i
dnf install cronie bind-utils c-ares chrony fontconfig gnutls libevent libicu libxml2 \
  libxslt mailcap net-tools perl-libs rsync xmlsec1 xmlsec1-openssl zip \
  policycoreutils-python-utils jq libzstd compat-openssl11 initscripts libcurl \
  firewalld sysstat tar gzip tmux --allowerasing
systemctl enable --now firewalld chronyd crond sysstat
```

삭제 목록에 `libcurl-minimal`만 있는지 보고 `y`를 누르세요.

**2-2. 설치 준비 (root)**

```bash
echo "<SOAR_PRIVATE_IP> $(hostname -f) $(hostname -s)" >> /etc/hosts
useradd -m phantom
mkdir -p /opt/phantom /opt/soar-setup
tar -xzf <설치 파일>.tgz -C /opt/soar-setup
chown -R phantom:phantom /opt/phantom /opt/soar-setup

cd /opt/soar-setup/splunk-soar
./soar-prepare-system --splunk-soar-home /opt/phantom --splunk-soar-user phantom \
  --https-port 8443 --firewall --no-prompt
```

- 압축을 `/opt`에 바로 풀지 마세요. `/opt` 권한이 바뀝니다.
- `--splunk-soar-user phantom`을 빼면 설치가 실패합니다.

**2-3. 설치 (phantom)**

```bash
tmux
su - phantom
umask 0022
cd /opt/soar-setup/splunk-soar
./soar-install --splunk-soar-home /opt/phantom --https-port 8443 --with-apps
```

**2-4. 첫 로그인:** `https://<SOAR 주소>:8443`에 `soar_local_admin` / `password`로 로그인해 **비밀번호를 바로 바꾸고**, **Administration > Company Settings > License**에서 라이선스를 등록합니다.

---

## 3. 폐쇄망 설치 (RHEL 9.6)

> **RHEL 9.6은 Splunk 공식 지원 버전이 아닙니다.** 장애 시 지원을 받지 못할 수 있고, `glibc`를 9.7용으로 올려야 하므로 서버 소유자의 승인이 필요합니다. 가능하면 9.6 서버 위에 RHEL 9.8 가상머신을 만들어 설치하세요.

| 스크립트 | 실행하는 곳 | 하는 일 |
|---|---|---|
| `build-bundle.sh` | 인터넷이 되는 RHEL 9 서버 | 필수 패키지를 받아 번들 생성 |
| `install-offline.sh` | 폐쇄망 서버 | 번들 설치. 번들 안에 자동으로 포함됨 |

**3-1. 번들 만들기** (인터넷이 되는 RHEL 9 서버. AWS의 RHEL 9.8 서버도 가능)

```bash
cd ~
curl -fsSL https://github.com/yoonki0704/Splunk/archive/refs/heads/main.tar.gz | tar -xz
cd Splunk-main/*SOAR*/offline-kit
sudo ./build-bundle.sh --target 9.6 --out /home/ec2-user/soar-offline-el9.6
```

`/home/ec2-user`에 `soar-offline-el9.6.tar`(약 120MB)와 `.sha256` 파일이 생깁니다. Mac으로 내려받습니다.

```bash
scp -i ~/.ssh/<키파일>.pem "ec2-user@<서버 공인 IP>:soar-offline-el9.6.tar*" ~/Downloads/
```

시험에 쓴 번들은 Rocky Linux RPM으로 만들었습니다. Red Hat 저장소와 DVD로 만드는 방법은 아직 시험하지 못했습니다.

**3-2. 반입과 설치** (폐쇄망 서버, root): 번들 파일 2개, SOAR 설치 파일, 라이선스를 반입합니다. **서버를 백업한 뒤** 필수 패키지를 설치하세요.

```bash
sha256sum -c soar-offline-el9.6.tar.sha256
tar -xf soar-offline-el9.6.tar && cd soar-offline-el9.6
./install-offline.sh --check --with-glibc   # 바뀔 내용만 확인
./install-offline.sh --with-glibc           # 설치
reboot
```

`--check` 결과에서 삭제되는 패키지는 `libcurl-minimal`뿐이어야 합니다. SOAR 설치는 [offline-kit 설명서](offline-kit/README.md)의 3번부터 이어서 합니다. 번들 안에도 같은 문서가 있습니다.

**3-3. 리허설:** 운영 서버에 적용하기 전에 인터넷을 막은 RHEL 9.6 서버에서 설치, 재부팅, pairing, 플레이북 실행까지 해 보세요. 9.8 테스트로는 이 과정을 검증할 수 없습니다.

**설치 후 주의:** 일반 `dnf update`는 하지 마세요. OS 버전이 올라갈 수 있습니다. 9.6용 `glibc` 보안 패치도 자동으로 적용되지 않으며, SOAR를 업그레이드할 때마다 다시 시험해야 합니다.

---

## 4. 문제 해결

| 증상 | 확인할 것 |
|---|---|
| 초기화 실패 (`Failed Splunk SOAR initialization`) | 서버 IP 할당, `/etc/hosts`, `/opt/phantom/var/log/phantom/initialize_log` |
| `GLIBC_2.35 not found` | 9.7용 `glibc` 설치와 재부팅 |
| 그 밖의 설치 오류 | `/opt/phantom/var/log/phantom/phantom_install_log` |

다음 단계: [ES 연동 가이드](SOAR_ES_Pairing_Guide.md)
