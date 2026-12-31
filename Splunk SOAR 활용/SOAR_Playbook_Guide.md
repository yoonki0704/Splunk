# SOAR 플레이북 가이드

pairing이 끝난 뒤 첫 플레이북을 실행하고, AI 에이전트로 플레이북을 만드는 방법입니다.

화면 순서는 공식 문서를 기준으로 정리했으며, 버전에 따라 메뉴 이름이 조금 다를 수 있습니다.

[← 문서 목록으로](README.md)

---

## 1. 첫 플레이북

finding에 노트 하나만 남기는 플레이북으로 시작합니다. 이것이 성공하면 ES와 SOAR의 양방향 연동이 확인됩니다.

### 방법 A. 화면에서 만들기

1. SOAR에서 **Home > Playbooks > + Playbook**을 누르고 유형을 **Enterprise Security**로 고릅니다.
2. Start 블록 뒤에 **Enterprise Security** 블록을 추가하고 `add finding or investigation note`를 선택합니다.
3. `id`는 데이터 선택 창에서 **Splunk Enterprise Security > finding > id**로 지정하고, 제목과 메모를 입력합니다.
4. End 블록까지 연결하고 저장합니다.

### 방법 B. 템플릿 가져오기

[splunk-soar-playbook](splunk-soar-playbook/) 폴더에 같은 일을 하는 템플릿이 있습니다. 폴더 안에서 실행하세요.

```bash
SOAR_HOST="<SOAR 주소>:8443"
SOAR_ADMIN=soar_local_admin

python3 scripts/pack_playbook.py pack templates/es_playbook_template.py \
  templates/es_playbook_template.json -o es.b64
printf '{"scm": "local", "force": true, "playbook": "%s"}' "$(tr -d '\n' < es.b64)" > es.json
curl -k -u "$SOAR_ADMIN" "https://$SOAR_HOST/rest/import_playbook" -d @es.json
```

`"force": true`는 `local` 저장소에 같은 이름의 플레이북이 있으면 덮어씁니다.

### 실행과 확인

1. ES의 **Mission Control > Analyst queue**에서 테스트용 finding이나 investigation을 엽니다.
2. **Automation** 탭에서 플레이북을 실행합니다.
3. **ES 화면에서** 노트가 생겼는지 봅니다.

---

## 2. 자동 실행 연결

1. ES에서 **Configure > Splunk SOAR > Automation rules > + Automation rule**을 누릅니다.
2. 테스트용 탐지(detection) 하나와 플레이북을 추가하고 **On**으로 저장합니다.
3. 탐지가 발생했을 때 플레이북이 실행되는지 봅니다.

- 자동 실행에는 **Enterprise Security 유형** 플레이북만 쓸 수 있습니다.
- 탐지 하나는 규칙 하나에만 넣을 수 있습니다.
- 차단이나 계정 잠금처럼 영향이 큰 동작은 승인 단계를 넣고, 충분히 시험한 뒤에 연결하세요.

---

## 3. 보안 장비 연동

ES의 **Configure > Splunk SOAR > Apps > Not configured**에서 앱을 골라 설정하고 **Test Connectivity**로 확인합니다.

폐쇄망에서는 VirusTotal처럼 인터넷이 필요한 앱을 쓸 수 없습니다. 방화벽, AD, 메일 서버 같은 내부 장비 위주로 고르세요.

---

## 4. 주의할 점

SOAR 8.8.1.2와 모의 ES 커넥터로 시험하며 확인한 내용입니다.

- **실행 상태 `success`를 그대로 믿지 마세요.** ES 동작이 실패하거나 finding이 비어 있어도 `success`로 나옵니다. 결과는 ES 화면에서 확인하세요.
- **SOAR 로컬 관리자로는 ES 유형 플레이북을 실행할 수 없습니다.** Splunk(ES) 계정이나 Automation 계정을 쓰세요.
- **pairing되지 않은 SOAR의 편집기에서 ES 플레이북을 저장하지 마세요.** `finding:id`가 단순 문자열로 바뀌어 동작하지 않습니다.

---

## 5. AI 에이전트용 skill

[splunk-soar-playbook](splunk-soar-playbook/)은 Cursor나 Claude Code가 플레이북을 정확하게 작성하도록 돕는 skill입니다. API 문서, ES 플레이북 규칙, 템플릿, 검사 스크립트가 들어 있습니다.

**설치** (`Splunk SOAR 활용` 폴더에서 실행)

```bash
# Cursor
mkdir -p ~/.cursor/skills && cp -r splunk-soar-playbook ~/.cursor/skills/

# Claude Code
mkdir -p ~/.claude/skills && cp -r splunk-soar-playbook ~/.claude/skills/
```

**요청 예시**

```
finding의 출발지 IP를 방화벽 앱으로 조회하고 결과를 노트로 남기는 ES 플레이북을 만들어줘
```

**검사**

```bash
python3 splunk-soar-playbook/scripts/validate_playbook.py my_playbook.py
```

검사 스크립트는 코드 형식만 봅니다. 동작 이름과 데이터 경로가 실제로 있는지는 SOAR에서 실행해야 알 수 있습니다. ES 동작의 파라미터는 ES 버전에 따라 다를 수 있으니 [ES 문서](splunk-soar-playbook/references/enterprise-security.md)의 조회 명령으로 확인하세요.

---

## 참고 자료

- [ES에서 플레이북 실행](https://help.splunk.com/en/splunk-enterprise-security-8/user-guide/8.6/mission-control/automate-your-investigation-response-with-actions-and-playbooks-in-splunk-enterprise-security)
- [Automation rules 설정](https://help.splunk.com/en/splunk-enterprise-security-8/administer/8.7/automation-with-playbooks/configure-automation-rules-to-run-playbooks-based-on-findings-in-splunk-enterprise-security)
- [ES에서 SOAR 앱 설정](https://help.splunk.com/en/splunk-enterprise-security-8/administer/8.7/automation-with-playbooks/configure-splunk-soar-apps-in-splunk-enterprise-security)
- [Splunk 공개 플레이북](https://github.com/phantomcyber/playbooks)
