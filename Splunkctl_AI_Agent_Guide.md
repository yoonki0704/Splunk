# splunkctl AI 에이전트 연동 가이드

Cursor, Claude Code, Codex 같은 AI 에이전트가 splunkctl로 Splunk를 조회하고, 사람의 승인을 받아 변경하도록 구성하는 방법입니다.

[← 문서 목록으로](README.md)

---

## 1. 동작 방식

```
사용자 ──자연어 요청──▶ AI 에이전트 ──터미널 명령──▶ sctl / sctl-search / sctl-admin ──▶ Splunk
   ▲                        │
   └──── 결과 요약, 승인 요청 ─┘
```

AI가 터미널에서 명령을 직접 실행하므로 Splunk용 API 연동이나 플러그인은 필요 없습니다. 준비할 것은 두 가지입니다.

1. [설치 및 연결 가이드](Splunkctl_Installation_Guide.md)를 끝내고 SSH 터널을 열어둡니다.
2. AI가 지킬 규칙을 Skill로 저장합니다.

---

## 2. Skill 만들기

**공식 Skill** (Claude Code, Codex용)

```bash
splunkctl skill install --agent claude --global
splunkctl skill install --agent codex --global
```

공식 Skill은 `splunkctl`을 직접 실행하는 기준이라 `sctl` 래퍼를 모릅니다. 이 가이드의 구성을 쓰려면 아래의 맞춤 Skill을 권장합니다.

**맞춤 Skill** (이 구성용)

아래 내용을 `SKILL.md`로 저장합니다.

| 도구 | 위치 |
|---|---|
| Cursor | `~/.cursor/skills/splunk-ops/SKILL.md` |
| Claude Code | `~/.claude/skills/splunk-ops/SKILL.md` |

```markdown
---
name: splunk-ops
description: Operates a Splunk Enterprise server through splunkctl wrapper commands (sctl, sctl-search, sctl-admin). Use when the user asks to check, search, troubleshoot, or change Splunk, including indexes, SPL searches, saved searches, dashboards, users, apps, license, or server health.
---

# Splunk operations with splunkctl

Splunk is reached through an SSH tunnel at https://localhost:8089. Answer in Korean.

## Commands

Always use these wrappers in ~/.local/bin, never plain splunkctl against the server.

- sctl: reads. Enforces --read-only and cannot run searches.
- sctl-search '<SPL>': SPL searches with the read account.
- sctl-admin: changes. For reads the read account is not permitted to do, use sctl-admin --read-only.

Pass -o json and filter with jq. Look up syntax with splunkctl <object> --help instead of guessing.

## Safety rules

1. Run sctl reads without asking.
2. Searches need --yes. Show the SPL and get approval first. Related searches can be approved together.
3. Point out SPL that changes data or has side effects: collect, outputlookup, delete, sendemail.
4. Before any change, show the exact command, the target, and its effect. Add --yes only after the user approves that command. Approval does not carry over to other changes.
5. For deletions, state that they cannot be undone and show the current state of the target first.
6. After a change, verify the result.
7. Never print, read out, or ask for token values. Never use splunkctl config set token.
8. Always include a time range in searches, starting narrow.

## Interpreting results

- Internal indexes can look empty or disabled to the read account. Confirm with sctl-admin --read-only before reporting a problem.
- Connection refused: the SSH tunnel is closed.
- Connection reset: the tunnel is open but splunkd is not running.
- 401: the token expired or was stored incorrectly.
- 403: the account lacks the capability named in the error.
```

---

## 3. 요청 예시

**조회와 분석**

> Splunk 상태를 점검하고 문제가 있으면 원인까지 정리해줘

> 최근 24시간 동안 어떤 데이터가 들어왔는지 sourcetype별로 보여줘

> 예약 검색 중에 자주 건너뛰는 것이 있는지 찾아줘

**변경**

> 보존 기간 7일인 `splunkctl_test` 인덱스를 만들어줘

> 1시간마다 에러 건수를 세는 저장된 검색을 만들어줘

변경 요청은 AI가 명령과 영향을 먼저 설명하고, 승인한 뒤에 실행해야 합니다.

---

## 4. 안전하게 쓰기

**Skill의 규칙은 AI에게 주는 지침이지 강제 차단이 아닙니다.** 실제로 막아주는 장치를 함께 쓰세요.

| 장치 | 막아주는 것 |
|---|---|
| `sctl`의 `--read-only` | 이 명령을 통한 모든 변경 |
| Splunk 계정 권한 | 토큰 주인에게 없는 권한의 작업 |
| `CONFIRMATION_REQUIRED` | `--yes` 없는 검색과 변경 |
| AI 도구의 명령 승인 설정 | 사람이 확인하지 않은 명령 실행 |

- AI 도구의 자동 실행 허용 목록에 **`sctl-admin`을 넣지 마세요.**
- 운영 서버는 조회용 토큰만 등록해서 시작하세요. 관리용 토큰이 없으면 변경할 수 없습니다.
- **조회와 검색 결과는 AI 모델로 전송됩니다.** 개인정보나 기밀 로그가 있다면 회사 정책부터 확인하세요.
- 토큰, 비밀번호, 키 파일 내용을 채팅에 붙여넣지 마세요.
- AI의 판단은 틀릴 수 있습니다. 중요한 결론은 근거가 된 명령과 결과를 함께 확인하세요.
