[AI-Tier_External_Splunk_Integration_Guide.md](https://github.com/user-attachments/files/36473256/AI-Tier_External_Splunk_Integration_Guide.md)
# AI-Tier ↔ 외부 Splunk 연결 가이드 (현장 설치용)

대상: Splunk AI Tier 1.0 (k0s, Rocky 9.6, 에어갭, root 전용) ↔ 외부 Splunk Enterprise 10.2 Search Head Cluster(SHC)
근거: 테스트 환경에서 처음부터 끝까지 연결에 성공한 절차 (2026-12-16), AI-Tier 재설치 후 이 문서대로 다시 진행해 Assistant 질문 응답까지 확인 (2026-12-17)

---

## 0. 전체 그림

```
사용자 브라우저 ──https──▶ Splunk Web (SH, :8000)
      │
      └──https──▶ AI-Tier 노드:30443 (saia-tls 프록시) ──http──▶ SAIA :30080
                                         ▲
Splunk SH 서버 (Test connection) ──https─┘

AI-Tier Pod (SAIA/SLIM) ──https──▶ Splunk SH :8089  (JWT 공개키 확인)
```

연결에 필요한 것은 네 가지입니다.

1. **JWT 신뢰**: Splunk가 JWT를 발급하고(`issuer_uri`), AI-Tier가 그 발급자를 신뢰합니다(`trustedIssuers`).
2. **HTTPS 프록시**: Splunk Web이 HTTPS면 SAIA도 HTTPS여야 합니다. 브라우저가 HTTPS 페이지에서 HTTP 요청을 막기 때문입니다(mixed-content).
3. **인증서 신뢰**: 브라우저와 Splunk 서버 **둘 다** 프록시 인증서를 믿어야 합니다.
4. **Assistant 설정**: Service URL을 프록시 주소로 지정합니다.

**어느 주소를 어디에 쓰나** (테스트 환경에서 가장 많이 헷갈린 부분)

| 쓰는 곳 | 넣는 주소 | 방향 |
|---|---|---|
| SH `issuer_uri` = AI-Tier `trustedIssuers` (2, 3장) | AI-Tier 노드에서 닿는 **SH 주소** (내부 IP나 대표 호스트명) | AI-Tier Pod → SH :8089 |
| 인증서 SAN, 4-5/5-3 `curl`, 브라우저 확인, Service URL (4~6장) | 사용자 PC와 SH가 **둘 다** 닿는 **AI-Tier 노드 주소** | 브라우저·SH → AI-Tier :30443 |

- 두 값은 서로 다른 방향이라 다른 주소입니다. 위쪽 두 값끼리, 아래쪽 값들끼리는 **글자 하나까지 같아야** 합니다.
- 예: `trustedIssuers`는 SH 내부 주소 `https://<SH_IP>:8089`, Service URL은 AI-Tier 노드 주소 `https://<AITIER_IP>:30443`. 클라우드 테스트 환경에서는 보통 앞쪽이 사설 IP, 뒤쪽이 공인 IP입니다.

> Splunk Web이 HTTP(`http://...:8000`)이고 ES가 없으면 2~3단계를 건너뛰고 `http://<노드IP>:30080`을 써도 됩니다. ES가 있거나 Splunk Web이 HTTPS라면 아래 전체 절차가 필요합니다.

---

## 1. 현장에서 먼저 확인할 정보

| 항목 | 예시 | 메모 |
|---|---|---|
| SH 멤버 IP·호스트명 | `<SH_IP_1>`~`<SH_IP_3>` | |
| SHC 대표 호스트명 | `splunksh.example.com` | AI-Tier 노드에서 DNS로 풀리는지 확인 |
| Splunk Web 방식 | https / http | ES가 있으면 https |
| 사용자가 접속할 AI-Tier 노드 IP나 호스트명 | `<AITIER_IP>` | 인증서 SAN과 Service URL에 그대로 씀 |
| 사내 CA 인증서 발급 가능 여부 | 가능 / 불가 | 불가하면 자체 서명 인증서 |
| `server.pem` 비밀번호 원문 | | `sslPassword`에 사용 |
| Splunk 실행 계정 | splunk / root | 재시작 명령이 달라짐 |

**방화벽 (사전 요청)**

| 출발지 | 목적지 | 포트 |
|---|---|---|
| 사용자 PC | AI-Tier 노드 | TCP 30443 |
| SH 멤버 전체 | AI-Tier 노드 | TCP 30443 |
| AI-Tier 노드 전체 | SH 멤버(또는 대표 호스트) | TCP 8089 |
| SH 멤버 전체 | AI-Tier 노드 | TCP 30081 (Toolkit SLIM을 쓸 때) |

---

## 2. Splunk 쪽: JWT 발급 설정 (SH 멤버 **전부**)

`$SPLUNK_HOME/etc/system/local/authentication.conf`

```ini
[oauth2_settings]
issuer_uri = https://splunksh.example.com:8089
certFile = $SPLUNK_HOME/etc/auth/server.pem
sslPassword = <server.pem 비밀번호 원문>
```

- `issuer_uri`
  - **모든 SH가 같은 `server.pem`을 쓰고 대표 호스트명이 있으면** 대표 호스트명 하나로 통일합니다.
  - 그렇지 않으면 각 SH가 자기 주소를 쓰고, 3단계 `trustedIssuers`에 모든 주소를 넣습니다.
- `sslPassword`
  - Splunk 기본 인증서라면 Splunk 문서의 기본 비밀번호를 사용합니다. 맞는지는 아래 명령으로 확인합니다 (`RSA key ok`면 정상).

    ```
    openssl rsa -in /opt/splunk/etc/auth/server.pem -passin pass:'<비밀번호>' -noout -check
    ```

  - 자체(사내) 인증서라면 `server.conf`의 `[sslConfig] sslPassword`에 처음 넣었던 **원문**을 씁니다. 파일 안의 `$7$...` 암호화 값은 쓸 수 없습니다.
  - 재시작하면 Splunk가 이 값을 자동으로 암호화합니다.
- `system/local`은 SHC deployer가 배포하지 않으므로 **멤버마다 직접** 넣고 한 대씩 재시작합니다.

재시작 (Splunk가 splunk 계정으로 돈다면):
```
su - splunk -c "/opt/splunk/bin/splunk restart"
```

---

## 3. AI-Tier 쪽: 발급자 신뢰 설정 (Admin)

### 3-1. kubectl 확인
```
kubectl get nodes
```
`localhost:8080 refused`가 나오면 kubeconfig가 지정되지 않은 것입니다. 먼저 설치 스크립트가 만든 파일을 찾아 기본 위치에 복사합니다.
```
ls -l /root/.kube/
cp /root/.kube/k0s-<cluster.name> /root/.kube/config
chmod 600 /root/.kube/config
kubectl get nodes
```
파일이 없으면 Controller에서 받아 옵니다. (root가 아닌 계정으로 SSH하는 환경이면 `"sudo /usr/local/bin/k0s kubeconfig admin"`)
```
mkdir -p /root/.kube
ssh root@<Controller IP> "/usr/local/bin/k0s kubeconfig admin" > /root/.kube/config
sed -i 's#server: .*#server: https://<Controller IP>:6443#' /root/.kube/config
chmod 600 /root/.kube/config
kubectl get nodes
```

### 3-2. `trustedIssuers`를 `issuer_uri`와 **글자 하나까지 똑같이** 설정
SH에서 현재 값을 확인합니다.
```
/opt/splunk/bin/splunk btool authentication list oauth2_settings | grep issuer_uri
```
Admin에서 리소스 이름을 확인하고 그 값 그대로 패치합니다. (`http`/`https`, 끝의 `/` 차이도 다른 값으로 봅니다)
```
kubectl get aiplatform -A      # NAME 칸 값이 아래 patch의 리소스 이름 (kubeconfig 파일 이름과 다름)
kubectl patch aiplatform ai-cluster-ai-platform -n ai-platform --type merge -p '{"spec":{"splunkConfiguration":{"trustedIssuers":["https://splunksh.example.com:8089"]}}}'
```
SH별 주소를 쓰는 경우에는 목록에 모두 넣습니다: `["https://<SH_IP_1>:8089","https://<SH_IP_2>:8089","https://<SH_IP_3>:8089"]`

반영을 확인합니다. operator가 ConfigMap을 바꾸고 SAIA/SLIM Pod를 다시 띄웁니다.
```
kubectl get cm -n ai-platform -o yaml | grep -i issuer
kubectl get pods -n ai-platform | grep -iE "saia|slim"
```

### 3-3. AI-Tier 노드 → Splunk 8089 확인
```
ssh root@<Controller IP> 'curl -sk -o /dev/null -w "%{http_code}\n" https://splunksh.example.com:8089/services/authorization/tokens-keys'
```
`200`이 나와야 합니다. `000`이면 방화벽이나 DNS 문제입니다.

---

## 4. AI-Tier 쪽: HTTPS 프록시 (saia-tls) 배포 (Admin)

nginx를 새로 설치하지 않습니다. **클러스터에 이미 있는 SAIA nginx 이미지**로 Pod를 하나 더 띄우므로 반입할 파일이 없습니다.

### 4-1. 인증서 준비

- **사내 CA 인증서 (권장)**: SAN에 사용자 접속 주소가 들어간 `saia.crt`와 `saia.key`를 받습니다.
- **자체 서명 인증서** (`<노드IP>`는 사용자와 SH가 접속할 주소):
```
openssl req -x509 -nodes -newkey rsa:2048 -days 365 -keyout saia.key -out saia.crt -subj "/CN=<노드IP>" -addext "subjectAltName=IP:<노드IP>"
```
  호스트명으로 접속한다면 `-subj "/CN=aitier.example.com" -addext "subjectAltName=DNS:aitier.example.com"`으로 바꿉니다.
  나중에 다른 주소로도 접속할 수 있게 하려면 SAN에 함께 넣습니다: `subjectAltName=IP:<노드IP>,IP:<다른IP>`
- **이미 만든 인증서가 있으면** 주소가 그대로인지 확인하고 재사용합니다. 새로 만들면 5-1과 브라우저 신뢰를 다시 해야 합니다.
```
openssl x509 -in saia.crt -noout -ext subjectAltName
```

### 4-2. 값 자동 확인
```
NGINX_IMAGE=$(kubectl get deploy -n ai-platform -o jsonpath='{range .items[*]}{range .spec.template.spec.containers[*]}{.image}{"\n"}{end}{end}' | grep -i nginx | head -1)
SAIA_SVC=$(kubectl get svc -n ai-platform --no-headers | awk '/:30080\//{print $1; exit}')
SAIA_PORT=$(kubectl get svc -n ai-platform --no-headers | grep -o '[0-9]*:30080/' | head -1 | cut -d: -f1)
echo "IMAGE=$NGINX_IMAGE  SVC=$SAIA_SVC  PORT=$SAIA_PORT"
```
세 값이 모두 채워져야 합니다.

### 4-3. 네임스페이스와 Secret
```
kubectl create namespace saia-tls
kubectl create secret tls saia-tls -n saia-tls --cert=saia.crt --key=saia.key
```

### 4-4. yaml 생성 (`cat`부터 `EOF`까지 한 번에)
```
cat > saia-tls.yaml <<'EOF'
apiVersion: v1
kind: ConfigMap
metadata:
  name: saia-tls-conf
  namespace: saia-tls
data:
  default.conf: |
    server {
      listen 8443 ssl;
      ssl_certificate     /etc/nginx/tls/tls.crt;
      ssl_certificate_key /etc/nginx/tls/tls.key;
      location / {
        if ($request_method = OPTIONS) {
          add_header Access-Control-Allow-Origin $http_origin always;
          add_header Access-Control-Allow-Credentials true always;
          add_header Access-Control-Allow-Headers $http_access_control_request_headers always;
          add_header Access-Control-Allow-Methods "GET, POST, PUT, DELETE, PATCH, OPTIONS" always;
          add_header Content-Length 0;
          return 204;
        }
        proxy_pass http://__SAIA_SVC__.ai-platform.svc.cluster.local:__SAIA_PORT__;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header Origin $http_origin;
        proxy_set_header Authorization $http_authorization;
        proxy_set_header splunk-client $http_splunk_client;
        proxy_set_header x-requested-with $http_x_requested_with;
        proxy_set_header x-stack-url $http_x_stack_url;
        proxy_hide_header Access-Control-Allow-Origin;
        proxy_hide_header Access-Control-Allow-Credentials;
        proxy_hide_header Access-Control-Allow-Headers;
        proxy_hide_header Access-Control-Allow-Methods;
        add_header Access-Control-Allow-Origin $http_origin always;
        add_header Access-Control-Allow-Credentials true always;
        add_header Access-Control-Allow-Headers $http_access_control_request_headers always;
        add_header Access-Control-Allow-Methods "GET, POST, PUT, DELETE, PATCH, OPTIONS" always;
        proxy_buffering off;
        proxy_read_timeout 3600s;
      }
    }
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: saia-tls
  namespace: saia-tls
spec:
  replicas: 1
  selector:
    matchLabels: {app: saia-tls}
  template:
    metadata:
      labels: {app: saia-tls}
    spec:
      containers:
      - name: nginx
        image: __NGINX_IMAGE__
        ports:
        - containerPort: 8443
        volumeMounts:
        - {name: conf, mountPath: /etc/nginx/conf.d}
        - {name: tls, mountPath: /etc/nginx/tls, readOnly: true}
      volumes:
      - name: conf
        configMap: {name: saia-tls-conf}
      - name: tls
        secret: {secretName: saia-tls}
---
apiVersion: v1
kind: Service
metadata:
  name: saia-tls
  namespace: saia-tls
spec:
  type: NodePort
  selector: {app: saia-tls}
  ports:
  - port: 8443
    targetPort: 8443
    nodePort: 30443
EOF
```

### 4-5. 값 채우고 배포
```
sed -i "s#__NGINX_IMAGE__#$NGINX_IMAGE#; s#__SAIA_SVC__#$SAIA_SVC#; s#__SAIA_PORT__#$SAIA_PORT#" saia-tls.yaml
grep -nE "image:|proxy_pass" saia-tls.yaml
kubectl apply -f saia-tls.yaml
kubectl get pods -n saia-tls
curl -k -s -o /dev/null -w "%{http_code}\n" https://<노드IP>:30443/health
```
Pod가 `Running`이고 `200`이 나오면 정상입니다.

CORS 응답도 확인합니다. **이 확인을 빼면 Test connection은 성공해도 질문에 답이 오지 않습니다.** `<Splunk Web 주소>`는 브라우저 주소창의 Splunk 주소입니다.
```
curl -k -si -X OPTIONS https://<노드IP>:30443/ \
  -H "Origin: https://<Splunk Web 주소>:8000" \
  -H "Access-Control-Request-Method: POST" \
  -H "Access-Control-Request-Headers: authorization,content-type,splunk-client" | grep -i access-control
```
`Access-Control-Allow-Headers: authorization,content-type,splunk-client`가 그대로 나와야 합니다.

- `ImagePullBackOff`가 나오면 SAIA Deployment의 `imagePullSecrets`를 `saia-tls` 네임스페이스로 복사해 Deployment에 추가합니다.
- yaml을 고친 뒤에는 `kubectl apply` 후 `kubectl rollout restart deploy/saia-tls -n saia-tls`까지 해야 nginx가 새 설정을 읽습니다.
- `CrashLoopBackOff`가 나오면 `kubectl logs -n saia-tls deploy/saia-tls`로 원인을 봅니다.

---

## 5. Splunk 서버가 프록시 인증서를 신뢰하도록 설정 (SH 멤버 **전부**)

**이 단계를 빼먹으면 Test connection이 실패합니다.** 테스트 환경에서 가장 오래 걸린 부분입니다.

### 5-1. 인증서를 OS 신뢰 목록에 추가

사내 CA라면 **CA 루트 인증서**를, 자체 서명이라면 `saia.crt`를 넣습니다. 개인키(`saia.key`)는 복사하지 않습니다.

Admin에서 (SH 멤버마다):
```
scp saia.crt root@<SH IP>:/tmp/
```
SH에서 (SSH가 안 되면 `cat saia.crt` 내용을 이 경로에 붙여 넣어도 됨):
```
cp /tmp/saia.crt /etc/pki/ca-trust/source/anchors/saia.crt
update-ca-trust
openssl verify -CAfile /etc/pki/tls/certs/ca-bundle.crt /tmp/saia.crt
```
결과가 `OK`여야 합니다.

### 5-2. Splunk Python이 OS 신뢰 목록을 쓰도록 지정

Assistant 앱의 Test connection은 Splunk Python(`requests`)으로 실행되는데, 기본으로는 OS 신뢰 목록을 보지 않습니다.

> **주의:** `echo ... >> splunk-launch.conf`로 바로 덧붙이면 마지막 줄에 붙어 버릴 수 있습니다. 테스트 환경에서 실제로 `ENABLE_CPUSHARES=trueREQUESTS_CA_BUNDLE=...`처럼 한 줄로 합쳐져 적용되지 않았습니다. 아래처럼 **줄바꿈을 먼저 넣고** 추가하세요.

```
printf '\nREQUESTS_CA_BUNDLE=/etc/pki/tls/certs/ca-bundle.crt\n' >> /opt/splunk/etc/splunk-launch.conf
grep -n -E "CPUSHARES|REQUESTS" /opt/splunk/etc/splunk-launch.conf
```
각 설정이 **서로 다른 줄**에 있어야 합니다.

재시작 후 적용을 확인합니다.
```
su - splunk -c "/opt/splunk/bin/splunk restart"
cat /proc/$(pgrep -o -f "splunkd.*-p 8089")/environ | tr '\0' '\n' | grep -E "^REQUESTS_CA_BUNDLE"
```

### 5-3. SH에서 프록시 접속 확인
```
curl -s -o /dev/null -w "%{http_code}\n" https://<노드IP>:30443/health
```
`-k` 없이 `200`이 나와야 합니다.

---

## 6. Assistant 설정 (Splunk Web)

1. **브라우저에서도 인증서 신뢰**
   - 사내 CA라면 이미 신뢰되어 있을 가능성이 큽니다.
   - 자체 서명이라면 Splunk와 같은 브라우저로 `https://<노드IP>:30443/health`를 열고 "고급 → 계속"을 누릅니다.
2. Splunk Web에 다시 로그인하고 Splunk AI Assistant 설정 화면을 엽니다.
3. **Service URL**에 `https://<노드IP>:30443`을 넣습니다. 포트는 포함하고, 끝에 `/`나 `/health`는 붙이지 않습니다.
4. **Test connection**을 누르고 저장합니다.
5. SHC라면 다른 멤버에도 같은 값이 들어갔는지 확인합니다. 빠진 멤버가 있으면 같은 값을 직접 넣습니다.
```
/opt/splunk/bin/splunk btool splunkaiassistant list saia_sok_configurations
```
   `saia_sok_url`과 `saia_endpoint`가 모두 `https://<노드IP>:30443`이어야 합니다.
6. Assistant에서 `hi` 같은 질문을 보내 답이 오는지 확인합니다. 테스트 환경에서는 `Hello! I'm SAIA, your expert Splunk assistant. How can I help you today?`가 왔습니다.
   - 답이 없으면 F12 → Network에서 `:30443`으로 가는 요청의 Status를 봅니다.
   - `204`와 `CORS error`면 4-5의 CORS 확인, `401`/`403`이면 3-2·3-3, 계속 `(pending)`이면 모델 Pod(`ray`/`serve`)가 아직 준비 중입니다.

---

## 7. 문제 해결 (테스트 환경에서 실제로 겪은 것)

| 증상 | 원인 | 조치 |
|---|---|---|
| 브라우저에서 `:30080/health` "사이트에 연결할 수 없음" (`nc`는 성공) | 회사 VPN이 비표준 포트 HTTP를 차단 | VPN을 끄고 테스트 |
| F12 Network에 `(blocked:mixed-content)` | Splunk Web은 https, SAIA는 http | 4단계 HTTPS 프록시 |
| Admin에서 `kubectl` → `localhost:8080 refused` | kubeconfig 없음 | 3-1단계 |
| Test connection 실패, `splunk_ai_assistant.log`에 `CERTIFICATE_VERIFY_FAILED: self-signed certificate` | Splunk Python이 프록시 인증서를 신뢰하지 않음 | 5단계 |
| 5단계를 했는데도 같은 에러 | `splunk-launch.conf`에서 두 설정이 한 줄로 붙음 | 줄을 나누고 재시작 (5-2) |
| Test connection은 성공, 질문에 답이 없음. F12 Network에 `204`(OPTIONS)와 `CORS error`(POST) | 프록시 허용 헤더에 `content-type` 없음 / CORS 헤더 중복 | 4-4 yaml의 `$http_access_control_request_headers`, `proxy_hide_header` 4줄 확인 후 `kubectl apply` + `kubectl rollout restart deploy/saia-tls -n saia-tls` |
| Assistant 질문 시 `401`/`403` | `trustedIssuers` ≠ `issuer_uri`, 또는 노드에서 8089에 접속할 수 없음 | 3-2, 3-3단계 |
| `splunkd.log`의 `sslv3 alert certificate unknown` (`webui`) | 브라우저가 Splunk Web(8000) 인증서를 경고로 거부한 것 | 연결 문제와 무관 |

**로그 위치**
- Test connection 결과 (SH):
```
grep "SubmitOnboardingFormHandlerSOK" /opt/splunk/var/log/splunk/splunk_ai_assistant.log | tail -2
```
- 프록시 접속 기록 (Admin):
```
kubectl logs -n saia-tls deploy/saia-tls --since=5m
```
- SAIA 백엔드 (Admin):
```
kubectl logs -n ai-platform deploy/ai-cluster-ai-platform-saia-saia-deployment --tail=50
```

---

## 8. 현장 체크리스트

- [ ] 방화벽: 사용자→노드 30443, SH→노드 30443, 노드→SH 8089
- [ ] SH 전체: `authentication.conf` `[oauth2_settings]` 적용, 재시작
- [ ] AI-Tier: `trustedIssuers` = `issuer_uri` (패치 후 SAIA/SLIM Pod 재시작 확인)
- [ ] 노드 → `tokens-keys` 결과 `200`
- [ ] 인증서 준비 (SAN = 사용자 접속 주소)
- [ ] saia-tls 배포, `https://<노드IP>:30443/health` 결과 `200`
- [ ] OPTIONS `curl`에서 `Access-Control-Allow-Headers`에 `content-type` 포함
- [ ] SH 전체: OS 신뢰 목록에 인증서 추가, `REQUESTS_CA_BUNDLE` 설정 (줄바꿈 확인), 재시작
- [ ] SH에서 `-k` 없이 `curl` → `200`
- [ ] 브라우저 인증서 신뢰
- [ ] Assistant Service URL `https://<노드IP>:30443`, Test connection 성공
- [ ] SHC 모든 멤버의 `splunkaiassistant.conf` 값 확인
- [ ] Assistant 질문에 답이 오는지 확인

---

## 9. AI-Tier를 재설치했을 때 다시 할 것

Splunk SH 쪽(2장, 5-2)은 그대로 두고 아래만 다시 합니다. 테스트 환경 재설치 때 이 순서로 복구했습니다.

1. kubeconfig 다시 지정 (3-1). 클러스터 인증서가 바뀌어 예전 파일은 쓸 수 없습니다.
2. `trustedIssuers` 다시 패치 (3-2). 재설치로 기본값으로 돌아갑니다.
3. `saia-tls` 다시 배포 (4장). 4-2의 세 값을 다시 확인합니다.
4. 노드 주소가 바뀌었으면 인증서를 새로 만들고 5-1, 브라우저 신뢰, Service URL을 다시 합니다. (AWS는 인스턴스를 다시 띄우면 공인 IP가 바뀝니다)
5. Test connection과 질문 응답 확인 (6장).
