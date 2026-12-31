# SOAR AWS 테스트 설치 가이드

ES가 이미 있는 AWS VPC에 SOAR 전용 EC2를 추가하고 SOAR를 설치하는 절차입니다.

기준: SOAR 8.8.1 (On-premises, unprivileged), RHEL 9.8

[← 문서 목록으로](README.md)

---

## 1. 버전과 라이선스 확인

**SOAR 버전을 ES 버전과 똑같이 맞출 필요는 없습니다.** 직접 설치한 ES 8.5 이상은 SOAR 7.0.0 이상과 pairing할 수 있습니다([ES 8.7 호환표](https://help.splunk.com/en/splunk-enterprise-security-8/release-notes-and-resources/8.7/splunk-enterprise-security-release-notes/compatibility-and-regional-availability)).

| 항목 | 확인할 것 |
|---|---|
| Splunk Enterprise | 9.4.0~9.4.2는 pairing이 지원되지 않습니다 |
| SOAR 라이선스 | 무료 Community 라이선스로는 pairing이 안 됩니다 |
| SOAR 서버 OS | 8.6~8.8은 [RHEL 9.7 이상](https://help.splunk.com/en/splunk-soar/soar-on-premises/install-and-upgrade-soar-on-premises/8.8.0/system-requirements/general-system-requirements)이 공식 지원 버전입니다 |

> **보안 공지:** [SVD-2026-1112](https://advisory.splunk.com/advisories/SVD-2026-1112)는 NGINX 취약점 해결책으로 SOAR 8.9.0 이상을 안내합니다. 공개된 8.8.1.2 설치 파일에는 NGINX 1.30.7이 들어 있는 것을 확인했지만, 운영에 쓸 버전은 Splunk에 확인하세요.

---

## 2. EC2 준비

| 항목 | 값 |
|---|---|
| OS | RHEL 9.8 |
| 크기 | m5.2xlarge (8 vCPU, 32GB) |
| 디스크 | 평가용 500GB 이상. 운영용은 `/opt/phantom`, `/opt/phantom/data`, `/opt/phantom/vault`에 500GiB씩 |
| 위치 | ES와 같은 VPC. ES와 SOAR는 별도 서버에 설치 |

**보안 그룹 인바운드 규칙**

| 대상 | 포트 | 허용할 출발지 |
|---|---|---|
| SOAR | 22 | 내 IP |
| SOAR | 8443 | ES 보안 그룹 (화면을 직접 열려면 내 IP도) |
| ES | 22 | 내 IP |
| ES | 8089 | SOAR 보안 그룹 |

`0.0.0.0/0`으로는 열지 마세요.

---

## 3. SOAR 설치

**3-1. 설치 파일을 서버로 복사합니다.** [다운로드 페이지](https://www.splunk.com/en_us/download/soar-free-trial.html)에서 `el9`용 `unpriv` 파일을 받습니다(약 3GB).

```bash
scp -i <키파일>.pem splunk_soar-unpriv-<버전>.tgz ec2-user@<SOAR_PUBLIC_IP>:/tmp/
```

**3-2. 필수 패키지를 설치합니다. (root)**

```bash
sudo -i
dnf install cronie bind-utils c-ares chrony fontconfig gnutls libevent libicu libxml2 \
  libxslt mailcap net-tools perl-libs rsync xmlsec1 xmlsec1-openssl zip \
  policycoreutils-python-utils jq libzstd compat-openssl11 initscripts libcurl \
  firewalld sysstat tar gzip tmux --allowerasing
systemctl enable --now firewalld chronyd crond sysstat
```

`--allowerasing`은 `libcurl-minimal`을 `libcurl`로 교체하는 데 필요합니다. 확인 질문이 나오면 삭제 목록에 `libcurl-minimal`만 있는지 보고 `y`를 누르세요.

**3-3. 설치를 준비합니다. (root)**

```bash
echo "<SOAR_PRIVATE_IP> $(hostname -f) $(hostname -s)" >> /etc/hosts

useradd -m phantom
mkdir -p /opt/phantom /opt/soar-setup
tar -xzf /tmp/splunk_soar-unpriv-<버전>.tgz -C /opt/soar-setup
chown -R phantom:phantom /opt/phantom /opt/soar-setup

cd /opt/soar-setup/splunk-soar
./soar-prepare-system --splunk-soar-home /opt/phantom --splunk-soar-user phantom \
  --https-port 8443 --firewall --no-prompt
```

- `Done preparing system`이 나와야 합니다.
- **압축을 `/opt`에 바로 풀지 마세요.** `/opt` 권한이 700으로 바뀌어 다른 프로그램이 접근하지 못합니다. 이미 그랬다면 `chown root:root /opt && chmod 755 /opt`로 되돌립니다.
- **`--splunk-soar-user phantom`을 빼지 마세요.** 설치 디렉터리 소유자가 root로 바뀌어 설치가 실패합니다.

**3-4. SOAR를 설치합니다. (phantom)** 연결이 끊겨도 계속되도록 `tmux` 안에서 실행합니다.

```bash
tmux
su - phantom
umask 0022
cd /opt/soar-setup/splunk-soar
./soar-install --splunk-soar-home /opt/phantom --https-port 8443 --with-apps
```

`Completed install of Splunk SOAR`가 나오면 끝입니다.

---

## 4. 첫 로그인

1. `https://<SOAR 주소>:8443`에 접속합니다. 아직 인증서 경고가 나옵니다.
2. `soar_local_admin` / `password`로 로그인하고 **비밀번호를 바로 바꿉니다**.
3. **Administration > Company Settings > License > Upload Key**에서 라이선스를 등록합니다.

다음 단계: [ES 연동 가이드](SOAR_ES_Pairing_Guide.md)

---

## 문제 해결

| 증상 | 확인할 것 |
|---|---|
| 필수 패키지가 없다는 오류 | 3-2의 `dnf install`을 다시 실행 |
| `Failed Splunk SOAR initialization` | `/etc/hosts` 등록, `/opt/phantom/var/log/phantom/initialize_log` |
| 그 밖의 설치 오류 | `/opt/phantom/var/log/phantom/phantom_install_log` |
