# Splunk SOAR 활용 가이드

Splunk SOAR 8.9(On-premises)를 설치하고 Splunk Enterprise Security(ES)와 연동(pairing)해 플레이북을 실행하기까지의 절차입니다.

| 순서 | 문서 | 내용 |
|---|---|---|
| 1 | [설치 가이드](SOAR_Installation_Guide.md) | AWS 테스트(RHEL 9.8), 폐쇄망(RHEL 9.6) |
| 2 | [ES 연동 가이드](SOAR_ES_Pairing_Guide.md) | 인증서, pairing, 로그인, 첫 플레이북, 문제 해결 |

| 폴더 | 내용 |
|---|---|
| [offline-kit](offline-kit/) | 폐쇄망용 RPM 번들 생성, 설치 스크립트 |
| [splunk-soar-playbook](splunk-soar-playbook/) | Cursor, Claude Code용 플레이북 작성 skill (영문) |

## 구성

```
분석가 PC ──▶ ES :8000, SOAR :8443
ES        ──▶ SOAR :8443
SOAR      ──▶ ES :8089
```

## 확인한 범위 (2026-12-31)

**SOAR 8.9 설치는 아직 시험하지 못했습니다.** 8.9.0은 출시됐지만 공개 다운로드 페이지에는 8.8.1.2까지만 있습니다. 아래 결과는 모두 8.8.x 기준입니다.

| 항목 | 결과 |
|---|---|
| AWS에서 설치, 사설 IP로 ES와 pairing | 성공 |
| RHEL 9.6 오프라인 설치 | 컨테이너에서 성공 (8.8.1.2). 실제 서버는 미확인 |
| 플레이북 템플릿 실행 | 모의 ES 커넥터로 성공 (8.8.1.2). 실제 ES는 미확인 |
| AWS에서 SSH 터널로 Login with Splunk | 미확인 |
