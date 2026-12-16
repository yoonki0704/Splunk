# AI-Tier 설치 가이드 🚀

---

## 전체 진행 순서

```
[사전작업 1] 새 EC2 인스턴스 준비
      ↓
[사전작업 2] Admin 서버 환경 구성
      ↓
[사전작업 3] MinIO + Docker Registry 구성
      ↓
[사전작업 4] Registry HTTP 허용 설정
      ↓
[사전작업 5] yaml 파일 작성
      ↓
[설치 실행] validate → install
```

## 참고 링크
```
AI-Tier Github - https://github.com/splunk/splunk-ai-operator/blob/main/tools/cluster_setup/DEPLOYMENT_GUIDE.md
VOC Portal - https://voc.splunk.com/alpha/aitierbaremetal?firstVisit=true
[VOC Download 링크]
https://download.splunk.com/products/ai_tier/beta/0.2/linux/ray-worker-gpu-build-preview.tar
https://download.splunk.com/products/ai_tier/beta/0.2/linux/saia-api-v2-build-preview.tar
https://download.splunk.com/products/ai_tier/beta/0.2/linux/ray-head-build-preview.tar
https://download.splunk.com/products/ai_tier/beta/0.2/linux/saia-data-loader-build-preview.tar
https://download.splunk.com/products/ai_tier/beta/0.2/linux/saia-api-build-preview.tar
https://download.splunk.com/products/ai_tier/beta/0.2/linux/Splunk_AI_Assistant_preview.tgz
```
---

## 사전작업 1: AI-Tier 설치 환경 준비

>> 필요한 EC2 인스턴스 구성

DEPLOYMENT_GUIDE.md 기준으로 **최소 5대의 서버**가 필요합니다.
> OS : RHEL version 9

| 역할 | 수량 | 권장 인스턴스 | CPU | RAM | 디스크 |
|------|------|-------------|-----|-----|--------|
| Controller | 1대 | `m5.2xlarge` | 4코어 | 8GB | 150GB |
| CPU Worker | 1대+ | `m5.4xlarge` | 8코어 | 32GB | 250GB |
| GPU Worker | **2대 필수** | `g6e.12xlarge` | 48코어 | 384GB | 550GB |
| Admin (MinIO + Registry) | 1대 | `t3.xlarge` | - | - | **450GB** (모델 다운로드용) |

> GPU Worker는 **반드시 2대** 필요합니다. (1대로는 AI 추론 스택이 동작하지 않아요.)
> GPU hardware : NVIDIA L40S or H100

>> Security Group 설정

**클러스터 전용 Security Group 1개 생성:**

```
Inbound Rules:
┌─────────────┬───────────────┬───────────────────────┐
│ Type        │ Port          │ Source                │
├─────────────┼───────────────┼───────────────────────┤
│ Custom TCP  │ 8132          │ 172.31.0.0/0          │
│ Custom TCP  │ 8088          │ 172.31.0.0/0          │
│ Custom TCP  │ 8089          │ 172.31.0.0/0          │
│ Custom TCP  │ 179           │ 172.31.0.0/0          │
│ Custom TCP  │ 2380          │ 172.31.0.0/0          │
│ Custom TCP  │ 8080          │ 172.31.0.0/0          │
│ Custom TCP  │ 8265          │ 172.31.0.0/0          │
│ Custom TCP  │ 10250         │ 172.31.0.0/0          │
│ Custom TCP  │ 5000          │ 172.31.0.0/0          │
│ Custom TCP  │ 8000          │ 172.31.0.0/0          │
│ Custom TCP  │ 9000          │ 172.31.0.0/0          │
│ Custom TCP  │ 9001          │ 172.31.0.0/0          │
│ Custom TCP  │ 6443          │ 172.31.0.0/0          │
│ Custom TCP  │ 30000 - 32767 │ 172.31.0.0/0          │
│ Custom UDP  │ 4789          │ 172.31.0.0/0          │
│ HTTP        │ 80            │ 172.31.0.0/0          │
│ HTTPS       │ 443           │ 172.31.0.0/0          │
│ SSH         │ 22            │ 172.31.0.0/0          │
└─────────────┴───────────────┴───────────────────────┘
```

> ✅ **모든 인스턴스(Admin 포함)를 이 Security Group 하나에 넣으세요.**

---

## 사전작업 2: Admin 서버 도구 설치

>> Admin 서버에서 사용할 도구들 설치:

```bash
# 기본 도구 설치
sudo yum install -y git jq curl wget

# kubectl 설치
cat <<EOF | sudo tee /etc/yum.repos.d/kubernetes.repo
[kubernetes]
name=Kubernetes
baseurl=https://pkgs.k8s.io/core:/stable:/v1.31/rpm/
enabled=1
gpgcheck=1
gpgkey=https://pkgs.k8s.io/core:/stable:/v1.31/rpm/repodata/repomd.xml.key
EOF

sudo yum install -y kubectl
kubectl version --client

# helm 설치
curl https://raw.githubusercontent.com/helm/helm/main/scripts/get-helm-3 | bash
echo $PATH
export PATH=$PATH:/usr/local/bin
helm version

# yq 설치
wget https://github.com/mikefarah/yq/releases/latest/download/yq_linux_amd64 \
  -O /usr/local/bin/yq
chmod +x /usr/local/bin/yq
yq --version

# AWS CLI 설치
sudo yum install -y awscli
aws --version

# 전체 확인
echo "=== 설치 확인 ===" && \
kubectl version --client && \
helm version && \
git --version && \
jq --version && \
yq --version && \
aws --version

# (버전 정보가 안보일 경우)
echo 'export PATH=$PATH:/usr/local/bin' >> ~/.bashrc
source ~/.bashrc

## Docker 설치
# RHEL에서 Docker 설치
sudo yum install -y yum-utils
sudo yum-config-manager \
  --add-repo \
  https://download.docker.com/linux/rhel/docker-ce.repo

sudo yum install -y docker-ce docker-ce-cli containerd.io

# Docker 시작
sudo systemctl enable docker
sudo systemctl start docker

# 현재 유저 docker 그룹 추가
sudo usermod -aG docker $USER
newgrp docker

# 확인
docker --version
sudo systemctl status docker | grep Active 
```


---

## 사전작업 3: Admin 서버 MinIO 구성
>> MinIO(Object Storage) 설치
```bash
# 데이터 저장 경로 생성
sudo mkdir -p /data/minio
sudo chown -R $USER:$USER /data/minio

# MinIO 바이너리 설치
sudo wget https://dl.min.io/server/minio/release/linux-amd64/minio \
  -O /usr/local/bin/minio
sudo chmod +x /usr/local/bin/minio

# MinIO 클라이언트 설치
sudo wget https://dl.min.io/client/mc/release/linux-amd64/mc \
  -O /usr/local/bin/mc
sudo chmod +x /usr/local/bin/mc

# MinIO systemd 서비스 등록
sudo mkdir -p /etc/minio
sudo tee /etc/minio/minio.env > /dev/null << 'EOF'
MINIO_ROOT_USER=<MINIO_ROOT_USER>
MINIO_ROOT_PASSWORD=<MINIO_ROOT_PASSWORD>
MINIO_VOLUMES=/data/minio
MINIO_OPTS=--address :9000 --console-address :9001
EOF

sudo tee /etc/systemd/system/minio.service > /dev/null << 'EOF'
[Unit]
Description=MinIO Object Storage
After=network-online.target

[Service]
User=root
EnvironmentFile=/etc/minio/minio.env
ExecStart=/usr/local/bin/minio server $MINIO_VOLUMES $MINIO_OPTS
Restart=always
RestartSec=5
LimitNOFILE=65536

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable minio
sudo systemctl start minio

# 확인
sleep 3
sudo systemctl status minio | grep Active
curl -s -o /dev/null -w "MinIO 상태: %{http_code}\n" \
  http://localhost:9000/minio/health/live

# MinIO 연결 설정
mc alias set local http://localhost:9000 \
  <MINIO_ROOT_USER> <MINIO_ROOT_PASSWORD>

# 버킷 생성
mc mb local/ai-platform-bucket

# 필수 폴더 구조 생성
mc mb local/ai-platform-bucket/model_artifacts
mc mb local/ai-platform-bucket/artifacts
mc mb local/ai-platform-bucket/conversations
mc mb local/ai-platform-bucket/config
mc mb local/ai-platform-bucket/storage_queue

# 확인
mc ls local/ai-platform-bucket
```

## 사전작업 4: Splunk AI Operator 설치 준비


> AI 모델 다운로드 정보 확인 🔍

README에 명시된 모델 목록(**HuggingFace**에서 다운로드):

| 모델 ID | 용도 |
|---------|------|
| `gemma-4-31b-it` | 기본 LLM (채팅, SPL 생성) |
| `gpt-oss-20b` | 보조 LLM |
| `all-minilm-l6-v2` | 문장 임베딩 / 시맨틱 검색 |
| `bi-encoder` | BGE 인코더 |
| `cross-encoder` | MS MARCO 크로스 인코더 |
| `e5-language-classifier` | 다국어 언어 감지 |
| `mbart-translator` | 다국어 번역 |
| `pii-classifier` | 개인정보 감지 |
| `uae-large` | 임베딩 모델 |
| `xlm-roberta-language-classifier` | 언어 분류기 |

**총 10개 모델, 120GB 이상**

>> Splunk AI Operator Github 레포지토리 클론

```bash
git clone https://github.com/splunk/splunk-ai-operator.git
cd splunk-ai-operator/tools/cluster_setup

# 파일 확인
ls -la
```

> my-cluster.yaml 설정 (k0s-cluster-config.yaml 파일을 복제)
```bash
cp k0s-cluster-config.yaml my-cluster.yaml
vi my-cluster.yaml
```

> AI 모델을 다운로드하기 전에 yaml파일(my-cluster.yaml)에 object storage 경로 수정 필요
```bash
# AI 모델 자동 다운로드를 false로 설정
  modelStaging:
    enabled: false

  objectStore:
    type: "minio"                                # aws | s3compat | minio | seaweedfs (external only for non-aws)
    bucket: "ai-platform-bucket-minio-us-east-2"
    endpoint: "http://<ADMIN_IP>:9000"              # CHANGE THIS: MinIO/SeaweedFS/S3 API endpoint
    auth:
      rootUser: "<MINIO_ROOT_USER>"          # CHANGE THIS — AWS_ACCESS_KEY_ID (AKIA…) or MinIO root user
      rootPassword: "<MINIO_ROOT_PASSWORD>"  # CHANGE THIS — AWS secret OR MinIO root password; NEVER commit real keys
```

> AI 모델을 수동으로 다운로드하는 방법

```bash
CONFIG_FILE=./my-cluster.yaml \
  ./k0s_cluster_with_stack.sh stage-artifacts
```

> 모델 파일들이 다운로드 되는 경로

```bash
cd /home/ec2-user/splunk-ai-operator/tools/artifacts_download_upload_scripts/model_artifacts/
```

---

## 사전작업 4: Admin 서버에서 Docker 설정

>> Docker Registry 컨테이너 최초 생성
```bash
sudo mkdir -p /data/registry

docker run -d \
  --name docker-registry \
  --restart always \
  -p 5000:5000 \
  -v /data/registry:/var/lib/registry \
  registry:2
```

>> Docker Registry HTTP 허용 설정
```bash
# Admin 서버에서 실행
REGISTRY_IP=<ADMIN_IP>
echo "Registry IP: ${REGISTRY_IP}"

sudo tee /etc/docker/daemon.json > /dev/null <<EOF
{
  "insecure-registries": ["${REGISTRY_IP}:5000"]
}
EOF

sudo systemctl restart docker
docker start docker-registry

# 확인
curl -s http://${REGISTRY_IP}:5000/v2/_catalog
```
>> 컨테이너 이미지 Download
```bash
wget https://download.splunk.com/products/ai_tier/beta/0.2/linux/ray-worker-gpu-build-preview.tar

wget https://download.splunk.com/products/ai_tier/beta/0.2/linux/saia-api-v2-build-preview.tar

wget https://download.splunk.com/products/ai_tier/beta/0.2/linux/ray-head-build-preview.tar

wget https://download.splunk.com/products/ai_tier/beta/0.2/linux/saia-data-loader-build-preview.tar

wget https://download.splunk.com/products/ai_tier/beta/0.2/linux/saia-api-build-preview.tar

wget https://download.splunk.com/products/ai_tier/beta/0.2/linux/Splunk_AI_Assistant_preview.tgz
```

### 컨테이너 이미지 Push

```bash
REGISTRY_IP=<ADMIN_IP>
REGISTRY="${REGISTRY_IP}:5000"

# /tmp의 tar 파일 로드 및 push
for TAR_FILE in /home/ec2-user/*.tar; do
  echo "=== 로드 중: ${TAR_FILE} ==="
  docker load -i ${TAR_FILE}
done

# 로드된 이미지 확인
docker images

# 이미지 태깅 및 push (실제 이미지명으로 수정)
ECR="658391232643.dkr.ecr.us-east-2.amazonaws.com/ml-platform"

declare -A IMAGE_MAP=(
["${ECR}/ray/ray-head:build-953"]="ray/ray-head:build-953"
["${ECR}/ray/ray-worker-gpu:build-953"]="ray/ray-worker-gpu:build-953"
["${ECR}/saia/saia-api:build-v2-main-c3b489d"]="saia/saia-api:build-v2-main-c3b489d"
["${ECR}/saia/saia-api-v2:build-v2-main-c3b489d"]="saia/saia-api-v2:build-v2-main-c3b489d"
["${ECR}/saia/saia-data-loader:build-v2-main-c3b489d"]="saia/saia-data-loader:build-v2-main-c3b489d"
)

for SRC in "${!IMAGE_MAP[@]}"; do
DEST="${REGISTRY}/${IMAGE_MAP[$SRC]}"
echo "=== Push: ${DEST} ==="
docker tag "${SRC}" "${DEST}"
docker push "${DEST}"
done

# Push 완료 확인
echo "=== Registry 이미지 목록 ==="
curl -s http://${REGISTRY}/v2/_catalog
```

### ★ 클러스터 노드 사전 설정 (가장 중요!) --> k0s_cluster_with_stack.sh 에서 image.registryInsecure: true 설정으로 해결됨
(저의 노가다로 이 힘들고 어려운 과정을 단순화 했습니다.)

**k0s 설치 전에** 모든 클러스터 노드에 Registry HTTP 허용 설정을 합니다:

```bash
SSH_KEY="/root/.ssh/<SSH_KEY>.pem"
SSH_USER="ec2-user"
REGISTRY_IP=<ADMIN_IP>

# 실제 노드 IP로 변경
CONTROLLER="<CONTROLLER_IP>"
CPU_WORKER="<CPU_WORKER_IP>"
GPU_WORKER_1="<GPU_WORKER_1_IP>"
GPU_WORKER_2="<GPU_WORKER_2_IP>"
ALL_NODES="${CONTROLLER} ${CPU_WORKER} ${GPU_WORKER_1} ${GPU_WORKER_2}"

for NODE_IP in ${ALL_NODES}; do
  echo "========================================="
  echo "노드 사전 설정: ${NODE_IP}"
  echo "========================================="
  ssh -i ${SSH_KEY} ${SSH_USER}@${NODE_IP} "

    # 1. passwordless sudo 설정
    echo '${SSH_USER} ALL=(ALL) NOPASSWD:ALL' | \
      sudo tee /etc/sudoers.d/${SSH_USER}

    # 2. k0s 설정 디렉토리 생성
    sudo mkdir -p /etc/k0s
    sudo mkdir -p /var/lib/k0s/containerd/io.containerd.grpc.v1.cri/hosts/${REGISTRY_IP}:5000

    # 3. containerd.toml 설정 (k0s 전용)
    sudo tee /etc/k0s/containerd.toml > /dev/null << EOF
version = 2

[plugins]
  [plugins.\"io.containerd.grpc.v1.cri\"]
    [plugins.\"io.containerd.grpc.v1.cri\".registry]
      config_path = \"/var/lib/k0s/containerd/io.containerd.grpc.v1.cri/hosts\"
EOF

    # 4. hosts.toml 설정 (HTTP 허용 핵심 설정)
    sudo tee /var/lib/k0s/containerd/io.containerd.grpc.v1.cri/hosts/${REGISTRY_IP}:5000/hosts.toml > /dev/null << EOF
server = \"http://${REGISTRY_IP}:5000\"

[host.\"http://${REGISTRY_IP}:5000\"]
  capabilities = [\"pull\", \"resolve\", \"push\"]
  skip_verify = true
EOF

    echo '--- containerd.toml 확인 ---'
    sudo cat /etc/k0s/containerd.toml

    echo '--- hosts.toml 확인 ---'
    sudo cat /var/lib/k0s/containerd/io.containerd.grpc.v1.cri/hosts/${REGISTRY_IP}:5000/hosts.toml

    echo '--- sudo 확인 ---'
    sudo whoami

    echo '완료: ${NODE_IP} ✅'
  "
  echo ""
done
```

---

## 사전작업 5: yaml 파일 작성

```bash

# Registry IP 확인
REGISTRY_IP=<ADMIN_IP>
echo "Registry IP: ${REGISTRY_IP}"
```

아래 내용으로 `my-cluster.yaml` 편집:

```yaml
cluster:
  name: ai-cluster
  region: ap-northeast-2
  sshKeyPath: /root/.ssh/<SSH_KEY>.pem
  sshUser: ec2-user

nodes:
  controllers: 1
  cpuWorkers: 1
  gpuWorkers: 2
  existingIPs:
    controllers:
      - <CONTROLLER_IP>      # Controller IP
    workers:
      - <CPU_WORKER_IP>      # CPU Worker IP
      - <GPU_WORKER_1_IP>      # GPU Worker 1 IP
      - <GPU_WORKER_2_IP>      # GPU Worker 2 IP

storage:
  storageClass: "local-path"
  vectorDbSize: "50Gi"
  minimumDiskSpace:
    controller: 90
    cpuWorker: 190
    gpuWorker: 480
  modelStaging:
    enabled: false
  objectStore:
    type: "minio"
    bucket: "ai-platform-bucket"
    endpoint: "http://<ADMIN_IP>:9000"   # MinIO IP:9000
    auth:
      rootUser: "<MINIO_ROOT_USER>"
      rootPassword: "<MINIO_ROOT_PASSWORD>"

images:
  registry: "<ADMIN_IP>:5000"            # Registry IP:5000
  operator:
    image: "docker.io/splunk/splunk-ai-operator:0.2.0"
  splunk:
    image: "docker.io/splunk/splunk:10.2-rhel9"
    operatorImage: "docker.io/splunk/splunk-operator:3.0.0"
  ray:
    headImage: "<ADMIN_IP>:5000/ray/ray-head:build-953"
    workerImage: "<ADMIN_IP>:5000/ray/ray-worker-gpu:build-953"
  weaviate:
    image: "docker.io/semitechnologies/weaviate:stable-v1.28-007846a"
  saia:
    apiImage: "<ADMIN_IP>:5000/saia/saia-api:build-v2-main-c3b489d"
    apiV2Image: "<ADMIN_IP>:5000/saia/saia-api-v2:build-v2-main-c3b489d"
    dataLoaderImage: "<ADMIN_IP>:5000/saia/saia-data-loader:build-v2-main-c3b489d"
  fluentBit:
    image: "docker.io/fluent/fluent-bit:1.9.6"
  otelCollector:
    image: "docker.io/otel/opentelemetry-collector-contrib:0.122.1"
  nginx:
    image: "docker.io/library/nginx:1.27-alpine"

operators:
  ray:
    version: "v1.2.2"
    modelVersion: "v0.3.14-36-g1549f5a"
    rayVersion: "2.53.0"
  certManager:
    installCRDs: true
  nvidia:
    devicePluginVersion: "v0.17.3"

kubernetes:
  namespace: ai-platform

files:
  splunkOperator: "./splunk-operator-cluster.yaml"
  aiPlatform: "./artifacts.yaml"

splunk:
  standaloneName: splunk-standalone

aiPlatform:
  name: "splunk-ai-stack"
  defaultAcceleratorType: "L40S"
  serviceTemplate:
    type: NodePort
    nodePort: 30080
  features:
    - name: "saia"
      version: "1.1.0"
  cpuScheduling:
    nodeSelector: {}
    tolerations: []
  gpuScheduling:
    nodeSelector: {}
    tolerations:
      - key: "nvidia.com/gpu"
        operator: "Equal"
        value: "true"
        effect: "NoSchedule"

metallb:
  install: false

imagePullSecrets:
  autoCreateECR: false

ecr:
  account: ""
  region: us-east-2
```

---

## 설치 실행

```bash
cd splunk-ai-operator/tools/cluster_setup

# Step 1: 검증
CONFIG_FILE=./my-cluster.yaml \
  ./k0s_cluster_with_stack.sh validate

# Step 2: 설치 (검증 통과 후)
CONFIG_FILE=./my_cluster.yaml \
  ./k0s_cluster_with_stack.sh install
```

로그 모니터링 (다른 터미널):

```bash
tail -f splunk-ai-operator/tools/cluster_setup/logs/k0s-install-*.log
```

---

## 📋 최종 체크리스트

```
□ 모든 EC2 같은 Security Group에 포함
□ Admin 서버 도구 설치 완료
□ MinIO 실행 중 (포트 9000)
□ Docker Registry 실행 중 (포트 5000)
□ 모든 이미지 Registry에 Push 완료
□ 모든 클러스터 노드에 hosts.toml 설정 완료
□ 모든 클러스터 노드 passwordless sudo 설정
□ my-cluster.yaml 작성 완료
□ validate 통과
```

## K0S Cluster 상태 정보 확인 (Admin -> Controller)
```
ssh -i /root/.ssh/<SSH_KEY>.pem ec2-user@<CONTROLLER_IP> "sudo k0s kubectl get nodes -A"
ssh -i /root/.ssh/<SSH_KEY>.pem ec2-user@<CONTROLLER_IP> "sudo k0s kubectl get pods -A"
ssh -i /root/.ssh/<SSH_KEY>.pem ec2-user@<CONTROLLER_IP> "sudo k0s kubectl get pods -n ai-platform -w"
```

## AI-Tier 내부 Splunk로 접속하기 위해 route 적용
```
ssh -i <로컬 키 경로>/<SSH_KEY>.pem -L 18000:localhost:8000 ec2-user@<CONTROLLER_PUBLIC_IP> \
  "sudo k0s kubectl port-forward -n ai-platform svc/splunk-splunk-standalone-standalone-service 8000:8000 --address=0.0.0.0"
```

## AI-Tier 내부 Splunk 패스워드 확인
```
export KUBECONFIG=~/.kube/k0s-ai-cluster

# Splunk admin 비밀번호 확인
kubectl get secret splunk-splunk-standalone-standalone-secret-v1 \
  -n ai-platform \
  -o jsonpath='{.data.password}' | base64 --decode && echo
```

## AI-Tier 내부 Splunk GUI 접속
브라우저 창에서
```
localhost:18000
```

## AI-Tier 내부 Splunk GUI접속후 AI Assistant for SPL 앱 설치
VOC Portal에 AI Assistant for SPL 앱 다운로드 및 설치
https://voc.splunk.com/alpha/aitierbaremetal?firstVisit=true
