# Splunk SOAR 활용 가이드

Splunk SOAR(On-premises)를 설치하고 Splunk Enterprise Security(ES)와 연동(pairing)한 뒤, 플레이북을 만들기까지의 절차입니다. AWS 테스트 환경에서 겪은 문제와 해결 방법을 함께 정리했습니다.

---

## 문서 목록

처음이라면 위에서부터 순서대로 보세요.

| 문서 | 내용 |
|---|---|
| [AWS 테스트 설치 가이드](SOAR_AWS_Test_Installation_Guide.md) | 버전 선택, EC2 준비, RHEL 9.8에 SOAR 설치 |
| [폐쇄망 RHEL 9.6 설치 가이드](SOAR_Airgap_RHEL9.6_Installation_Guide.md) | 인터넷이 안 되는 RHEL 9.6 서버에 설치, 반입 파일, 위험 요소 |
| [ES 연동 가이드](SOAR_ES_Pairing_Guide.md) | 인증서, pairing, Login with Splunk, 문제 해결 |
| [플레이북 가이드](SOAR_Playbook_Guide.md) | 첫 플레이북, 자동 실행, AI 에이전트용 skill 사용법 |

| 폴더 | 내용 |
|---|---|
| [offline-kit](offline-kit/) | 폐쇄망용 RPM 번들을 만들고 설치하는 스크립트 |
| [splunk-soar-playbook](splunk-soar-playbook/) | Cursor, Claude Code에서 쓰는 플레이북 작성 skill (영문) |

---

## 전체 구성

```
분석가 PC ──https──▶ Splunk Web (ES, :8000)
    │
    └─────https──▶ SOAR (:8443)

ES ──https──▶ SOAR :8443   (pairing, 플레이북 실행 요청)
SOAR ──https──▶ ES :8089   (finding 조회, 결과 기록)
```

- ES와 SOAR는 **서로 접속**할 수 있어야 합니다. 한쪽만 열려 있으면 pairing이 실패합니다.
- pairing에 쓴 ES 주소는 **분석가의 브라우저에서도** 접속돼야 합니다. Login with Splunk 버튼이 그 주소로 이동하기 때문입니다.

---

## 환경별 차이

| 항목 | AWS 테스트 | 폐쇄망 운영 |
|---|---|---|
| SOAR 서버 OS | RHEL 9.8 | RHEL 9.6 (**Splunk 공식 지원 아님**) |
| 패키지 설치 | `dnf`로 온라인 설치 | 오프라인 번들 |
| `glibc` | 그대로 사용 | 9.7용으로 업데이트 필요 |
| 설치 프로그램 | 그대로 사용 | OS 최소 버전 기준 한 줄 변경 |
| 방화벽 | 보안 그룹 + firewalld | 사내 방화벽 + firewalld |
| Login with Splunk | PC에서 사설 IP에 닿지 않아 SSH 터널 필요 | PC가 사내망에 있으면 바로 사용 |

---

## 어디까지 확인했나 (2026-12-31)

| 항목 | 상태 |
|---|---|
| AWS에서 SOAR 설치, 사설 IP로 ES와 pairing | 실제 환경에서 성공 |
| RHEL 9.6에 SOAR 8.8.1 오프라인 설치, 로그인, 앱 설치 | 네트워크를 차단한 **컨테이너**에서 성공 |
| 플레이북 템플릿 import와 실행 | SOAR 8.8.1.2와 **모의 ES 커넥터**로 성공 |
| 실제 RHEL 9.6 서버(커널, systemd, SELinux) | 미확인 |
| SSH 터널을 통한 Login with Splunk | 미확인 |
| 플레이북이 실제 ES에 노트를 남기는지 | 미확인 |
| SOAR 8.9 | 미확인 (설치 파일을 구하지 못함) |

> 운영 서버에 적용하기 전에, 인터넷을 막은 RHEL 9.6 서버에서 설치부터 pairing까지 한 번 리허설하세요.
