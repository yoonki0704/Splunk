# Splunk SOAR 8.8.1 오프라인 설치 번들

인터넷이 안 되는 RHEL 9 서버에 SOAR를 설치하는 데 필요한 RPM과 설치 스크립트입니다.
RHEL 9.6은 SOAR 8.8.1의 공식 지원 버전(9.7 이상)이 아닙니다.

## 구성

| 파일 | 용도 |
|---|---|
| `install-offline.sh` | 대상 서버에서 필수 패키지 설치 |
| `rpms/` | 필수 패키지와 모든 의존성 |
| `glibc/` | RHEL 9.7용 glibc. 9.7 미만 서버용 번들에만 있음 |
| `keys/RPM-GPG-KEY` | RPM 서명 확인용 공개키 |
| `packages.txt` | 필수 패키지 목록 |
| `TARGET` | 이 번들을 쓸 수 있는 RHEL 버전 |
| `SHA256SUMS` | 파일별 체크섬 |

SOAR 설치 파일(`splunk_soar-unpriv-8.8.1.2-5e64ea7c-el9-x86_64.tgz`, 약 3GB)은
번들을 만들 때 `--soar-tgz`를 지정한 경우에만 `soar/`에 들어 있습니다. 없으면 따로 반입하세요.

## 1. 반입 전 확인

대상 서버에서 아래 결과를 미리 받아 두세요.

```bash
cat /etc/redhat-release
rpm -qa | sort > rpm-qa.txt
ip -br addr
```

- OS 버전이 `TARGET`과 정확히 같아야 합니다. 다른 버전의 RPM을 섞으면 OpenSSL 등
  기존 패키지가 바뀌거나 삭제될 수 있습니다.
- 랜카드에 IP가 할당되어 있어야 합니다. 루프백만 있으면 SOAR 초기화가 실패합니다.
- 9.6 서버는 glibc 변경을 서버 소유자가 승인해야 합니다. 승인이 없으면 SOAR 8.8.1을 설치할 수 없습니다.
- 작업 전에 서버 백업이나 스냅샷을 만드세요.

## 2. 필수 패키지 설치 (root)

```bash
sha256sum -c soar-offline-el9.6.tar.sha256
tar -xf soar-offline-el9.6.tar
cd soar-offline-el9.6

./install-offline.sh --check --with-glibc   # 바뀔 내용만 확인
./install-offline.sh --with-glibc           # 실제 설치
reboot
```

RHEL 9.7 이상용 번들에는 `--with-glibc`와 재부팅이 필요 없습니다.

`--check` 결과에서 `Removing`에 나올 수 있는 것은 `libcurl-minimal`뿐입니다. 같은 기능을
포함한 `libcurl`로 교체됩니다. 다른 패키지가 삭제될 상황이면 스크립트가 스스로 멈춥니다.

재부팅한 뒤 확인합니다.

```bash
cat /etc/redhat-release     # 9.6 그대로
rpm -q glibc                # 2.34-231 이상
```

## 3. SOAR 설치 준비 (root)

`<서버IP>`와 설치 파일 경로를 실제 값으로 바꾸세요.

```bash
echo "<서버IP> $(hostname -f) $(hostname -s)" >> /etc/hosts
systemctl enable --now firewalld

useradd -m phantom
mkdir -p /opt/phantom /opt/soar-setup
tar -xzf <경로>/splunk_soar-unpriv-8.8.1.2-5e64ea7c-el9-x86_64.tgz -C /opt/soar-setup
cd /opt/soar-setup/splunk-soar

# RHEL 9.6에서만: 설치 프로그램의 최소 버전 기준을 변경
sed -i.bak 's/OsFamilyType.el9: "9.7"/OsFamilyType.el9: "9.6"/' install/install_common.py

chown -R phantom:phantom /opt/phantom /opt/soar-setup
./soar-prepare-system --splunk-soar-home /opt/phantom --splunk-soar-user phantom \
    --https-port 8443 --firewall --no-prompt
```

- `/opt`에 바로 풀지 마세요. 압축 파일이 `/opt` 자체의 권한을 700으로 바꿔 다른 프로그램이
  접근하지 못하게 됩니다.
- `--splunk-soar-user phantom`을 빼지 마세요. 빠지면 설치 디렉터리 소유자가 root로 바뀝니다.
- 마지막에 `Done preparing system`이 나와야 합니다.

## 4. SOAR 설치 (phantom)

```bash
su - phantom
umask 0022
cd /opt/soar-setup/splunk-soar
./soar-install --splunk-soar-home /opt/phantom --https-port 8443 --with-apps --offline
```

`Completed install of Splunk SOAR`가 나오면 끝입니다. 중간에 실패하면 원인을 고치고 같은 명령을
다시 실행하세요. 멈춘 단계부터 이어집니다.

`https://<서버IP>:8443`에 `soar_local_admin` / `password`로 로그인하고 **비밀번호를 바로 바꾸세요**.

## 문제가 생기면

| 증상 | 확인할 것 |
|---|---|
| `이 번들은 RHEL x용인데` | 서버 버전에 맞는 번들을 새로 만듭니다 |
| `기존 패키지가 삭제될 수 있어 중단` | 표시된 패키지와 `rpm-qa.txt`를 보고 원인을 확인합니다 |
| `GLIBC_2.35 not found` | `--with-glibc`로 다시 실행하고 재부팅합니다 |
| `Failed Splunk SOAR initialization` | `/opt/phantom/var/log/phantom/initialize_log`, 서버 IP, `/etc/hosts` |
| 그 밖의 설치 오류 | `/opt/phantom/var/log/phantom/phantom_install_log` |

## 번들 직접 만들기

`offline-kit` 폴더의 `build-bundle.sh`를 인터넷이 되는 RHEL 9 서버에서 root로 실행합니다.
Red Hat이 서명한 RPM이 필요하면 이 방법을 쓰세요.

```bash
# 방법 A: 서버에 등록된 Red Hat 저장소 사용
./build-bundle.sh --target 9.6 --soar-tgz /root/splunk_soar-unpriv-8.8.1.2-5e64ea7c-el9-x86_64.tgz

# 방법 B: RHEL 9.6과 9.7의 DVD ISO 사용
mkdir -p /mnt/rhel96 /mnt/rhel97
mount -o loop,ro rhel-9.6-x86_64-dvd.iso /mnt/rhel96
mount -o loop,ro rhel-9.7-x86_64-dvd.iso /mnt/rhel97
./build-bundle.sh --target 9.6 --source /mnt/rhel96 --glibc-source /mnt/rhel97
```

다른 버전은 `--target 9.8`처럼 지정합니다. 9.8용 번들은 9.6 서버에서 실행되지 않습니다.
