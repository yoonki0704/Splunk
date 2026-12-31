# SOAR와 ES 연동(pairing) 가이드

SOAR 인증서를 만들고 ES와 pairing한 뒤, Login with Splunk로 로그인하는 절차입니다. 마지막에 실제로 겪은 문제와 해결 방법이 있습니다.

기준: SOAR 8.8.1, ES 8.7 (직접 설치)

[← 문서 목록으로](README.md)

---

## 0. 주소부터 정하기

pairing에서 생긴 문제는 대부분 주소 때문이었습니다. **아래 조건을 모두 만족하는 주소**를 먼저 정하세요.

| 주소 | 어디에서 접속돼야 하나 | 쓰는 곳 |
|---|---|---|
| SOAR 주소 | ES 서버, 분석가 PC | 인증서 SAN, pairing 화면의 Base URL |
| ES 주소 | SOAR 서버, 분석가 PC | pairing 화면의 ES 주소 |

- **폐쇄망:** 사내 DNS 호스트명을 권합니다. 사설 IP도 됩니다. 나중에 IP가 바뀌어도 호스트명은 그대로 쓸 수 있습니다.
- **AWS 테스트:** 사설 IP를 씁니다. 공인 IP는 EC2를 중지했다 켜면 바뀔 수 있습니다. 대신 PC에서는 [5장](#5-login-with-splunk)의 터널이 필요합니다.

이 문서에서는 다음처럼 표기합니다.

| 표기 | 의미 |
|---|---|
| `<SOAR_HOST>` | SOAR 호스트명. 예: `soar.internal.example` |
| `<SOAR_IP>` | ES에서 접속하는 SOAR의 IP |
| `<ES_ADDR>` | SOAR에서 접속하는 ES의 호스트명 또는 IP |

---

## 1. SOAR 인증서 만들기 (SOAR 서버, root)

ES는 SOAR 인증서의 발급자와 주소를 모두 검사합니다. **처음부터 끝까지 같은 root 셸에서** 실행하세요. 중간에 계정을 바꾸면 변수가 사라집니다.

사내 CA가 있으면 CA를 만드는 명령은 건너뛰고, `soar.csr`을 사내 CA에 보내 같은 SAN으로 발급받으세요.

```bash
sudo -i
mkdir -p /root/soar-certs && chmod 700 /root/soar-certs && cd /root/soar-certs

SOAR_HOST="<SOAR_HOST>"
SOAR_IP="<SOAR_IP>"

# CA
openssl req -x509 -newkey rsa:4096 -sha256 -days 3650 -nodes \
  -keyout soar-ca.key -out soar-ca.pem -subj "/CN=My SOAR Private CA" \
  -addext "basicConstraints=critical,CA:TRUE" \
  -addext "keyUsage=critical,keyCertSign,cRLSign"

# SOAR 서버 인증서
openssl req -newkey rsa:2048 -nodes -keyout httpd_cert.key -out soar.csr -subj "/CN=$SOAR_HOST"
printf "basicConstraints=CA:FALSE\nkeyUsage=digitalSignature,keyEncipherment\nextendedKeyUsage=serverAuth\nsubjectAltName=DNS:%s,IP:%s\n" "$SOAR_HOST" "$SOAR_IP" > san.ext
openssl x509 -req -in soar.csr -CA soar-ca.pem -CAkey soar-ca.key -CAcreateserial \
  -days 825 -sha256 -extfile san.ext -out httpd_cert.crt

# 확인: OK와 함께, SAN에 위에서 넣은 주소가 보여야 함
openssl verify -CAfile soar-ca.pem httpd_cert.crt
openssl x509 -in httpd_cert.crt -noout -ext subjectAltName
```

기존 인증서를 백업하고 교체합니다. 파일 교체는 root로, nginx 재시작만 `phantom`으로 합니다.

```bash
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

`soar-ca.pem`만 ES 서버의 `/tmp`로 복사합니다. **`soar-ca.key`는 서버 밖으로 내보내지 마세요.**

---

## 2. ES 준비

**2-1. 권한**

- **Settings > Roles**에서 `ess_analyst`, `ess_user`, `mc_admin`에 `soar_user` 권한을 추가합니다.
- pairing할 관리자 계정에 `admin_all_objects`, `es_soar_settings_admin`, `soar_user`가 모두 있어야 합니다.

**2-2. CA 등록 (ES 8.5~8.7)**

이 버전은 화면에서 인증서를 올릴 수 없어 파일에 직접 추가합니다. ES 8.8 이상은 pairing 화면에서 업로드하므로 건너뜁니다. 설치 경로가 `/opt/splunk`이고 `splunk` 계정으로 실행 중이라고 가정했습니다.

```bash
D=/opt/splunk/etc/apps/missioncontrol/certificates
sudo mkdir -p $D
sudo cp -p $D/soar_cert_bundle.pem $D/soar_cert_bundle.pem.bak 2>/dev/null
cat /tmp/soar-ca.pem | sudo tee -a $D/soar_cert_bundle.pem >/dev/null
sudo chown -R splunk:splunk $D
sudo chmod 644 $D/soar_cert_bundle.pem
```

서치 헤드 클러스터라면 이 파일을 Deployer로 배포해야 합니다.

---

## 3. 양방향 연결 확인

pairing 전에 확인하면 대부분의 실패를 막을 수 있습니다. **pairing 화면에 넣을 주소를 그대로** 쓰세요.

**ES → SOAR** (ES 서버에서)

```bash
curl --cacert /tmp/soar-ca.pem -u soar_local_admin "https://<SOAR 주소>:8443/rest/app?page_size=1"
```

| 결과 | 원인과 조치 |
|---|---|
| `{"count": ...` | 정상 |
| `Could not resolve host` | DNS 또는 `/etc/hosts`에 SOAR 등록 |
| 응답 없음, timeout | 방화벽(보안 그룹, firewalld)에서 8443 허용 |
| `no alternative certificate subject name matches` | 접속한 주소가 인증서 SAN에 없음. SAN에 있는 주소를 쓰거나 1장에서 재발급 |
| 인증 실패 (401) | SOAR 계정과 비밀번호 확인 |

**SOAR → ES** (SOAR 서버에서)

```bash
curl -sk -o /dev/null -w '%{http_code}\n' --max-time 10 https://<ES_ADDR>:8089/services/server/info
```

`401`이나 `200`이면 정상입니다. `000`이면 방화벽에서 SOAR → ES 8089를 허용하세요.

---

## 4. Pairing

1. ES에서 **Configurations > Splunk SOAR > Pairing > Start pairing**을 누릅니다.
2. Base URL에 `https://<SOAR 주소>:8443`, 계정에 `soar_local_admin`을 입력합니다.
3. 표시된 **ES 주소를 확인**합니다. 0장에서 정한 주소가 아니면 주소 부분만 고칩니다.
4. ES 8.8 이상이면 `soar-ca.pem`을 올립니다.
5. **Next**를 누릅니다. 양쪽 연결을 시험하는 단계입니다.
6. 역할을 연결하고 **Finish pairing**을 누릅니다.

| ES 역할 | SOAR 역할 |
|---|---|
| `mc_admin` | Automation engineer |
| `ess_analyst` | Incident commander |
| `ess_user` | Observer |

Pairing 화면에 paired 상태와 역할 목록이 보이면 완료입니다. SOAR 로그인 화면에도 **Login with Splunk** 버튼이 생깁니다.

> 역할이 연결된 ES 사용자는 이후 LDAP 대신 Login with Splunk로만 SOAR에 로그인할 수 있습니다. `soar_local_admin`은 기존처럼 ID와 비밀번호로 로그인합니다.

---

## 5. Login with Splunk

버튼을 누르면 브라우저가 **pairing 때 저장된 ES 주소**의 Splunk Web으로 이동합니다(SOAR 8.8.1 코드에서 확인). 따라서 PC에서 그 주소가 열려야 합니다.

### 폐쇄망

PC, ES, SOAR가 모두 사내망에 있으면 사설 IP로 pairing해도 됩니다. 단, 다음을 확인하세요.

- [ ] 분석가 PC에서 `https://<ES_ADDR>:8000`과 `https://<SOAR 주소>:8443`이 열림
- [ ] Splunk Web이 **HTTPS**로 동작 (버튼은 pairing 주소와 같은 `https`를 사용)
- [ ] 로그인할 ES 계정의 역할이 pairing의 역할 목록에 있음

Splunk Web이 HTTP라면 ES 서버에서 HTTPS를 켭니다. Splunk가 재시작되고 접속 주소가 `https://`로 바뀌니 사용자에게 미리 알리세요.

```bash
sudo -u splunk /opt/splunk/bin/splunk enable web-ssl
sudo -u splunk /opt/splunk/bin/splunk restart     # systemd로 관리하면: sudo systemctl restart Splunkd
```

### AWS 테스트 (Mac)

집이나 사무실의 PC에서는 AWS 사설 IP가 열리지 않습니다. ES 서버를 거치는 SSH 터널을 쓰면 pairing을 바꾸지 않아도 됩니다.

**5-1. 터널을 엽니다.** 아무 출력 없이 멈춰 있으면 정상입니다. 창을 닫지 마세요.

```bash
chmod 400 ~/.ssh/<키파일>.pem
ssh -i ~/.ssh/<키파일>.pem -N -D 1080 ec2-user@<ES_PUBLIC_IP>
```

**5-2. 새 터미널 탭에서 터널용 Chrome을 엽니다.**

```bash
open -na "Google Chrome" --args --user-data-dir="$HOME/soar-test-chrome" --proxy-server="socks5://127.0.0.1:1080"
```

**5-3. 새로 열린 Chrome에서 로그인합니다.**

1. `https://<ES 사설 IP>:8000`을 열고 인증서 경고를 허용합니다.
2. `https://<SOAR 사설 IP>:8443`을 열고 똑같이 허용합니다.
3. **Login with Splunk**를 누르고 ES 계정으로 로그인합니다.

끝나면 터널 탭에서 `Ctrl + C`를 누릅니다.

---

## 6. 문제 해결

먼저 ES에서 pairing 로그를 봅니다.

```
index=_internal source=*mc_es_soar_pairing.log | sort - _time
```

SOAR에 저장된 pairing 상태는 이렇게 확인합니다.

```bash
curl -k -u soar_local_admin https://<SOAR 주소>:8443/rest/enterprise_security/pairing
```

**실제로 겪은 문제**

| 증상 | 원인 | 해결 |
|---|---|---|
| `cp: cannot stat '/certs/httpd_cert.crt'` | `su phantom`으로 새 셸이 열려 `S` 변수가 사라짐 | 1장을 한 root 셸에서 실행 |
| `phantom is not in the sudoers file` | `phantom`으로 `sudo` 사용 | sudo 권한을 주지 말고 파일 교체는 root로 |
| Next를 눌러도 진행되지 않음. `curl`은 `no alternative certificate subject name matches` | Base URL에 인증서에 없는 공인 IP를 사용 | Base URL과 ES 주소를 사설 IP로 변경 |
| Login with Splunk를 누르면 접속 불가 | ES 사설 IP로 이동하는데 PC에서 닿지 않음 | 5장의 SSH 터널 |

**그 밖에 확인할 것**

| 증상 | 확인할 것 |
|---|---|
| 역할 목록이 비어 있음 | 2-1의 `soar_user` 권한 |
| 연결은 정상인데 pairing 실패 | ES **Settings > Data inputs**에서 `Create and Store SOAR JWK key pair`, `Create and Ingest Splunk tokens required by SOAR as credentials`가 Enabled인지 |
| `already paired` | 이전 시도가 남은 상태. [Cisco 문서](https://www.cisco.com/c/en/us/support/docs/security/splunk-security/splunk-soar/0/SPLK053278-unable-to-pair-cannot-pair-your-soar-instance-is-a.html)의 초기화 절차 |
| nginx가 시작되지 않음 | `/opt/phantom/var/log/nginx/error.log`. 급하면 `.bak` 파일로 되돌리고 재시작 |

**주소를 바꿔 다시 pairing할 때:** Unpair하면 등록한 인증서가 지워집니다. ES의 `soar_cert_bundle.pem`을 먼저 다른 위치에 백업하고, Unpair 뒤에 없어졌으면 복원하세요. 역할 연결은 다시 해야 하고, SOAR의 플레이북은 지워지지 않습니다.

---

## 참고 자료

- [ES와 SOAR pairing (ES 8.9 문서)](https://help.splunk.com/en/splunk-enterprise-security-8/administer/8.9/configuration-and-settings/automation-providers-in-splunk-enterprise-security/pair-splunk-enterprise-security-with-splunk-soar)
- [pairing 문제 해결 (Cisco)](https://www.cisco.com/c/en/us/support/docs/security/splunk-security/splunk-enterprise-security/0/SPLK053418-troubleshooting-splunk-es-and-soar-pairing-issues.html)
