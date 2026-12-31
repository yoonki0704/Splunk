# SOAR 오프라인 설치 번들

인터넷이 안 되는 RHEL 9 서버에 SOAR 필수 패키지를 설치하는 스크립트입니다. SOAR 설치 파일(약 3GB)은 따로 반입합니다.

| 파일 | 용도 |
|---|---|
| `check-soar.sh` | SOAR 설치 파일이 이 방법에 맞는지 점검 |
| `build-bundle.sh` | 인터넷이 되는 RHEL 9 서버에서 번들 생성 |
| `install-offline.sh` | 폐쇄망 서버에서 번들 설치 |
| `packages.txt` | 필수 패키지 목록 |

> SOAR 8.8.1.2로 시험했습니다. 다른 버전은 `check-soar.sh`로 먼저 점검하세요.

## 1. 번들 만들기

```bash
# 등록된 Red Hat 저장소 사용
sudo ./build-bundle.sh --target 9.6

# 또는 RHEL 9.6, 9.7 DVD 사용
sudo ./build-bundle.sh --target 9.6 --source /mnt/rhel96 --glibc-source /mnt/rhel97
```

`--target`은 폐쇄망 서버의 OS 버전과 정확히 같아야 합니다. 다른 버전의 RPM을 섞으면 기존 패키지가 삭제될 수 있습니다.

## 2. 필수 패키지 설치 (폐쇄망 서버, root)

먼저 서버를 백업하고 `rpm -qa | sort > rpm-qa.txt`로 현재 상태를 남기세요.

```bash
sha256sum -c soar-offline-el9.6.tar.sha256
tar -xf soar-offline-el9.6.tar && cd soar-offline-el9.6
./install-offline.sh --check --with-glibc   # 바뀔 내용만 확인
./install-offline.sh --with-glibc           # 설치
reboot
```

삭제되는 패키지는 `libcurl-minimal`뿐이어야 합니다. 그 외가 있으면 스크립트가 멈춥니다. RHEL 9.7 이상이면 `--with-glibc`와 재부팅은 필요 없습니다.

## 3. SOAR 설치 준비 (root)

```bash
echo "<서버IP> $(hostname -f) $(hostname -s)" >> /etc/hosts
systemctl enable --now firewalld
useradd -m phantom
mkdir -p /opt/phantom /opt/soar-setup
tar -xzf <설치 파일>.tgz -C /opt/soar-setup
cd /opt/soar-setup/splunk-soar

# RHEL 9.6에서만: OS 최소 버전 기준 변경. 마지막 줄에 "9.6"이 보여야 함
sed -i.bak -E 's/(OsFamilyType\.el9: )"9\.[0-9]+"/\1"9.6"/' install/install_common.py
grep 'OsFamilyType.el9: "9' install/install_common.py

chown -R phantom:phantom /opt/phantom /opt/soar-setup
./soar-prepare-system --splunk-soar-home /opt/phantom --splunk-soar-user phantom \
  --https-port 8443 --firewall --no-prompt
```

## 4. SOAR 설치 (phantom)

```bash
su - phantom
umask 0022
cd /opt/soar-setup/splunk-soar
./soar-install --splunk-soar-home /opt/phantom --https-port 8443 --with-apps --offline
```

중간에 실패하면 원인을 고치고 같은 명령을 다시 실행하세요. `https://<서버IP>:8443`에 `soar_local_admin` / `password`로 로그인해 **비밀번호를 바로 바꿉니다**.

오류 로그는 `/opt/phantom/var/log/phantom/`의 `phantom_install_log`와 `initialize_log`에 있습니다.
