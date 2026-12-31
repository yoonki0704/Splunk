# SOAR 폐쇄망 RHEL 9.6 설치 가이드

인터넷이 안 되고 OS를 RHEL 9.6으로 고정해야 하는 서버에 SOAR 8.8.1을 설치하는 방법입니다.

기준: SOAR 8.8.1.2 (`splunk_soar-unpriv-8.8.1.2-5e64ea7c-el9-x86_64.tgz`)

[← 문서 목록으로](README.md)

---

## 1. 먼저 알아둘 것

> **RHEL 9.6은 SOAR 8.8.1의 공식 지원 버전이 아닙니다(9.7 이상 필요).** 장애 시 Splunk 지원을 받지 못할 수 있습니다. 운영 적용 전에 서버 소유자의 승인을 받으세요.

**9.6에서 막히는 곳은 두 군데입니다.**

| 문제 | 해결 |
|---|---|
| 설치 프로그램이 9.7 미만을 거부 | `install/install_common.py`의 버전 기준 한 줄 변경 |
| `GLIBC_2.35 not found`로 실행 실패 | `glibc`만 9.7용으로 업데이트. OS는 9.6 그대로 |

**남는 위험**

- 9.6용 `glibc` 보안 패치가 자동으로 적용되지 않습니다.
- SOAR를 업그레이드할 때마다 9.6에서 다시 시험해야 합니다.

**개별 패키지 변경까지 금지된 서버라면 이 방법은 쓸 수 없습니다.** 다음 대안을 검토하세요.

1. 9.6 서버 위에 RHEL 9.8 가상머신을 만들고 그 안에 설치 (공식 지원 버전 사용, 가장 권장)
2. RHEL 9를 세부 버전 제한 없이 지원하는 [SOAR 8.5](https://help.splunk.com/en/splunk-soar/soar-on-premises/install-and-upgrade-soar-on-premises/8.5.0/system-requirements/general-system-requirements) 설치 (NGINX 취약점 대책 필요)

---

## 2. 사전 확인

**서버 사양**

| 항목 | SOAR 서버 | ES 서버 (운영) |
|---|---|---|
| CPU | 4~8코어 | 최소 물리 16코어 (32 vCPU) |
| 메모리 | 32GB 권장 | 최소 32GB |
| 디스크 | 500GiB × 3 + OS (RAID 구성 후 실제 용량 기준) | 로그양과 보관 기간에 따라 산정 |

ES와 SOAR는 별도 서버에 설치합니다.

**미리 받아 둘 정보** (SOAR 서버에서 실행)

```bash
cat /etc/redhat-release
rpm -qa | sort > rpm-qa.txt
ip -br addr
```

**미리 신청할 것**

| 항목 | 내용 |
|---|---|
| 방화벽 | ES → SOAR 8443, SOAR → ES 8089, 분석가 PC → ES 8000과 SOAR 8443 |
| DNS | ES와 SOAR의 사내 호스트명 |
| 시간 | 두 서버가 같은 NTP 서버를 사용 |
| 백업 | 작업 전 서버 백업 방법 |
| 변경 승인 | `glibc` 업데이트, 공식 지원 버전이 아니라는 점 |

---

## 3. 반입 파일 준비 (인터넷이 되는 곳)

| 파일 | 크기 | 준비 방법 |
|---|---|---|
| SOAR 설치 파일 | 약 3GB | [다운로드 페이지](https://www.splunk.com/en_us/download/soar-free-trial.html) |
| 오프라인 RPM 번들 `soar-offline-el9.6.tar`와 `.sha256` | 약 120MB | 아래 명령으로 생성 |
| SOAR 라이선스 파일 | | Splunk 담당자 |

RPM 번들은 용량 때문에 이 저장소에 올리지 않았습니다. [offline-kit](offline-kit/)의 스크립트로 만듭니다.

```bash
# 인터넷이 되는 RHEL 9 서버에서, offline-kit 폴더 안에서 실행
sudo ./build-bundle.sh --target 9.6
```

RHEL 9.6과 9.7의 DVD ISO로도 만들 수 있습니다. [offline-kit 설명서](offline-kit/README.md#번들-직접-만들기)를 보세요.

- **9.8 서버에서 `dnf download`로 받은 RPM을 9.6에 그대로 쓰지 마세요.** OpenSSL이 바뀌거나 `audit` 같은 기존 패키지가 삭제될 수 있습니다. `build-bundle.sh`는 `--target` 버전 기준으로 받습니다.
- 시험에 쓴 번들은 Rocky Linux가 서명한 호환 RPM으로 만들었습니다. Red Hat 저장소와 DVD로 만드는 방법은 아직 시험하지 못했으니, 만든 뒤 리허설 서버에서 먼저 설치해 보세요.

---

## 4. 설치

서버에서 실행할 명령은 **[offline-kit 설명서](offline-kit/README.md)의 2~4단계**에 있습니다. 번들 안에도 같은 문서가 들어 있어 폐쇄망에서 볼 수 있습니다.

| 순서 | 계정 | 하는 일 | 성공 표시 |
|---|---|---|---|
| 1 | root | 체크섬 확인, 바뀔 내용 미리 보기 (`--check`) | `Removing`에 `libcurl-minimal`만 있음 |
| 2 | root | 필수 패키지와 `glibc` 설치, 재부팅 | `glibc` 2.34-231 이상, OS는 9.6 그대로 |
| 3 | root | 버전 기준 변경, `soar-prepare-system` | `Done preparing system` |
| 4 | phantom | `soar-install --offline` | `Completed install of Splunk SOAR` |
| 5 | 브라우저 | 로그인, 비밀번호 변경, 라이선스 등록 | |

일반 `dnf update`는 하지 마세요. OS 버전이 올라갈 수 있습니다.

다음 단계: [ES 연동 가이드](SOAR_ES_Pairing_Guide.md)

---

## 5. 리허설

폐쇄망에 반입하기 전에 **인터넷을 막은 RHEL 9.6 서버**에서 처음부터 끝까지 해 보세요. RHEL 9.8에서의 테스트로는 이 번들을 검증할 수 없습니다.

- [ ] 번들과 SOAR 설치 파일만으로 설치 완료
- [ ] 재부팅 후 SOAR 서비스가 자동으로 시작
- [ ] SELinux가 켜진 상태에서 정상 동작
- [ ] ES와 pairing 성공
- [ ] Login with Splunk 로그인 성공
- [ ] 테스트 플레이북이 ES에 노트를 남김
