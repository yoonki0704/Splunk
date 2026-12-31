# SOAR와 ES 연동 가이드

[← 문서 목록으로](README.md)

## 1. 주소 정하기

문제는 대부분 주소에서 생깁니다. **ES, SOAR, 분석가 PC 모두에서 접속되는 주소**를 쓰세요.

- **폐쇄망:** 사내 호스트명 또는 사설 IP
- **AWS:** 사설 IP. PC에서는 [5장](#5-login-with-splunk)의 터널로 접속

---

## 2. 인증서 만들기 (SOAR 서버)

SOAR의 기본 인증서는 ES가 신뢰하지 않아 pairing이 실패합니다. 그래서 다음 순서로 신뢰를 설정합니다.

1. SOAR 서버에서 CA와 SOAR 인증서를 만들어 적용합니다. (2장)
2. CA 인증서 `soar-ca.pem`을 ES에 등록합니다. (3장)
3. ES에서 SOAR로 접속해 확인한 뒤 pairing합니다. (3, 4장)

중간에 계정을 바꾸지 말고 **한 root 셸에서** 끝까지 실행하세요. 사내 CA가 있으면 `soar.csr`을 보내 같은 SAN으로 발급받아도 됩니다.

```bash
sudo -i
mkdir -p /root/soar-certs && chmod 700 /root/soar-certs && cd /root/soar-certs
SOAR_HOST="<SOAR 호스트명>"
SOAR_IP="<SOAR IP>"

openssl req -x509 -newkey rsa:4096 -sha256 -days 3650 -nodes \
  -keyout soar-ca.key -out soar-ca.pem -subj "/CN=My SOAR Private CA" \
  -addext "basicConstraints=critical,CA:TRUE" \
  -addext "keyUsage=critical,keyCertSign,cRLSign"
openssl req -newkey rsa:2048 -nodes -keyout httpd_cert.key -out soar.csr -subj "/CN=$SOAR_HOST"
printf "basicConstraints=CA:FALSE\nkeyUsage=digitalSignature,keyEncipherment\nextendedKeyUsage=serverAuth\nsubjectAltName=DNS:%s,IP:%s\n" "$SOAR_HOST" "$SOAR_IP" > san.ext
openssl x509 -req -in soar.csr -CA soar-ca.pem -CAkey soar-ca.key -CAcreateserial \
  -days 825 -sha256 -extfile san.ext -out httpd_cert.crt

S=/opt/phantom/etc/ssl
cp -p $S/certs/httpd_cert.crt $S/certs/httpd_cert.crt.bak
cp -p $S/private/httpd_cert.key $S/private/httpd_cert.key.bak
install -o phantom -g phantom -m 644 httpd_cert.crt $S/certs/httpd_cert.crt
install -o phantom -g phantom -m 600 httpd_cert.key $S/private/httpd_cert.key
restorecon -v $S/certs/httpd_cert.crt $S/private/httpd_cert.key
su - phantom -c '/opt/phantom/bin/phsvc restart nginx'

# "Verify return code: 0 (ok)"가 나와야 함
openssl s_client -connect localhost:8443 -CAfile soar-ca.pem </dev/null 2>/dev/null | grep "Verify return code"
```

ES 서버로 보낼 `soar-ca.pem`을 `/tmp`에 둡니다. **`soar-ca.key`는 내보내지 마세요.**

```bash
install -m 644 soar-ca.pem /tmp/soar-ca.pem
```

내 PC(Mac)를 거쳐 ES 서버의 `/tmp`로 복사합니다. 폐쇄망에서는 사내에서 허용된 방법으로 복사하세요.

```bash
scp -i ~/.ssh/<키파일>.pem ec2-user@<SOAR 공인 IP>:/tmp/soar-ca.pem .
scp -i ~/.ssh/<키파일>.pem soar-ca.pem ec2-user@<ES 공인 IP>:/tmp/
```

---

## 3. ES가 SOAR를 신뢰하도록 설정 (ES 서버)

**3-1. 권한:** **Settings > Roles**에서 `ess_analyst`, `ess_user`, `mc_admin`에 `soar_user`를 추가합니다. pairing할 관리자에게는 `admin_all_objects`, `es_soar_settings_admin`, `soar_user`가 모두 필요합니다.

**3-2. CA 등록 (ES 8.5~8.7만):** 이 파일에 있는 CA가 발급한 인증서를 ES가 신뢰합니다. ES 8.8 이상은 pairing 화면에서 올립니다. 서치 헤드 클러스터는 Deployer로 배포하세요.

```bash
D=/opt/splunk/etc/apps/missioncontrol/certificates
sudo mkdir -p $D
sudo cp -p $D/soar_cert_bundle.pem $D/soar_cert_bundle.pem.bak 2>/dev/null
cat /tmp/soar-ca.pem | sudo tee -a $D/soar_cert_bundle.pem >/dev/null
sudo chown -R splunk:splunk $D && sudo chmod 644 $D/soar_cert_bundle.pem
```

**3-3. 연결 확인:** pairing 화면에 넣을 주소를 그대로 쓰세요.

```bash
# ES 서버에서: {"count": ... 가 나오면 정상
curl --cacert /tmp/soar-ca.pem -u soar_local_admin "https://<SOAR 주소>:8443/rest/app?page_size=1"

# SOAR 서버에서: 401 또는 200이면 정상
curl -sk -o /dev/null -w '%{http_code}\n' --max-time 10 https://<ES 주소>:8089/services/server/info
```

---

## 4. Pairing

1. ES에서 **Configurations > Splunk SOAR > Pairing > Start pairing**을 누릅니다.
2. Base URL에 `https://<SOAR 주소>:8443`, 계정에 `soar_local_admin`을 입력합니다.
3. 표시된 **ES 주소**가 1장에서 정한 주소인지 확인하고, 다르면 고칩니다.
4. ES 8.8 이상이면 `soar-ca.pem`을 올리고 **Next**를 누릅니다.
5. 역할을 연결하고 **Finish pairing**을 누릅니다.

| ES 역할 | SOAR 역할 |
|---|---|
| `mc_admin` | Automation engineer |
| `ess_analyst` | Incident commander |
| `ess_user` | Observer |

역할이 연결된 ES 사용자는 이후 LDAP 대신 Login with Splunk로만 SOAR에 로그인합니다.

---

## 5. Login with Splunk

버튼을 누르면 브라우저가 pairing에 쓴 ES 주소의 Splunk Web으로 이동합니다. PC에서 그 주소가 열려야 하고, Splunk Web이 **HTTPS**여야 합니다.

HTTP라면 ES 서버에서 켭니다. Splunk가 재시작되고 접속 주소가 `https://`로 바뀝니다.

```bash
sudo -u splunk /opt/splunk/bin/splunk enable web-ssl
sudo -u splunk /opt/splunk/bin/splunk restart     # systemd로 관리하면: sudo systemctl restart Splunkd
```

**AWS에서만 (Mac):** 터널을 열어 둔 채, 새 터미널 탭에서 터널용 Chrome을 실행합니다.

```bash
ssh -i ~/.ssh/<키파일>.pem -N -D 1080 ec2-user@<ES 공인 IP>
```

```bash
open -na "Google Chrome" --args --user-data-dir="$HOME/soar-test-chrome" --proxy-server="socks5://127.0.0.1:1080"
```

그 Chrome에서 `https://<ES 사설 IP>:8000`과 `https://<SOAR 사설 IP>:8443`의 인증서 경고를 각각 허용한 뒤 로그인합니다.

---

## 6. 첫 플레이북

finding에 노트 하나만 남기는 플레이북으로 양방향 연동을 확인합니다.

1. SOAR에서 **Home > Playbooks > + Playbook**을 누르고 유형을 **Enterprise Security**로 고릅니다.
2. **Enterprise Security** 블록의 `add finding or investigation note`를 추가하고, `id`를 데이터 선택 창에서 **finding > id**로 지정합니다.
3. 메모를 입력하고 End까지 연결해 저장합니다.
4. ES의 **Mission Control > Analyst queue**에서 테스트용 finding을 열고 **Automation** 탭에서 실행합니다.
5. **ES 화면에서** 노트를 확인합니다. 실패해도 실행 상태는 `success`로 나올 수 있습니다.

자동 실행은 ES의 **Configure > Splunk SOAR > Automation rules**에서 탐지와 플레이북을 연결합니다. 차단이나 계정 잠금은 승인 단계를 넣고 충분히 시험한 뒤 연결하세요.

- SOAR 로컬 관리자로는 ES 유형 플레이북을 실행할 수 없습니다. ES 계정을 쓰세요.
- 폐쇄망에서는 VirusTotal처럼 인터넷이 필요한 앱을 쓸 수 없습니다.
- AI 에이전트로 만들려면 [splunk-soar-playbook](splunk-soar-playbook/) 폴더를 `~/.cursor/skills/`나 `~/.claude/skills/`에 복사하세요.

---

## 7. 문제 해결

pairing 로그: `index=_internal source=*mc_es_soar_pairing.log | sort - _time`

| 증상 | 원인과 해결 |
|---|---|
| `cp: cannot stat '/certs/httpd_cert.crt'` | 계정을 바꿔 `S` 변수가 사라짐. 2장을 한 root 셸에서 실행 |
| nginx가 시작되지 않음 | `/opt/phantom/var/log/nginx/error.log` 확인. 급하면 `.bak` 파일로 복원 |
| Next가 진행되지 않음, `no alternative certificate subject name` | 접속한 주소가 인증서에 없음. 2장에서 넣은 주소를 쓰거나 재발급 |
| `curl` 응답 없음 또는 `000` | 방화벽에서 8443(ES → SOAR), 8089(SOAR → ES) 허용 |
| 연결은 정상인데 pairing 실패 | ES **Settings > Data inputs**에서 이름에 `SOAR`가 있는 입력 2개(`Create and Store SOAR JWK key pair`, `Create and Ingest Splunk tokens required by SOAR as credentials`)가 켜져 있는지 확인 |
| Login with Splunk 접속 불가 | PC에서 ES 주소가 열리지 않거나 Splunk Web이 HTTP. 5장 확인 |
| 역할 목록이 비어 있음 | `soar_user` 권한 추가 |
| `already paired` | [Cisco 문서](https://www.cisco.com/c/en/us/support/docs/security/splunk-security/splunk-soar/0/SPLK053278-unable-to-pair-cannot-pair-your-soar-instance-is-a.html)의 초기화 절차 |

주소를 바꿔 다시 pairing하려면 Unpair 전에 `soar_cert_bundle.pem`을 백업하세요. Unpair하면 인증서가 지워집니다.

참고: [공식 pairing 문서](https://help.splunk.com/en/splunk-enterprise-security-8/administer/8.9/configuration-and-settings/automation-providers-in-splunk-enterprise-security/pair-splunk-enterprise-security-with-splunk-soar), [pairing 문제 해결 (Cisco)](https://www.cisco.com/c/en/us/support/docs/security/splunk-security/splunk-enterprise-security/0/SPLK053418-troubleshooting-splunk-es-and-soar-pairing-issues.html)
