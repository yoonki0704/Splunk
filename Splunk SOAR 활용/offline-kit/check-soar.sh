#!/bin/bash
# SOAR 설치 파일이 RHEL 9.6 우회 설치와 packages.txt에 맞는지 확인 (설치하지 않음)
set -euo pipefail

[ $# = 1 ] && [ -f "$1" ] || { echo "사용법: ./check-soar.sh <splunk_soar-unpriv-....el9-x86_64.tgz>" >&2; exit 2; }
HERE=$(cd "$(dirname "$0")" && pwd)
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT

echo "파일: $(basename "$1") (1~2분 걸립니다)"
tar -xzf "$1" -C "$WORK" splunk-soar/install/install_common.py ||
    { echo "[실패] 설치 프로그램 구조가 다릅니다. 이 가이드의 방법을 쓸 수 없습니다."; exit 1; }
GLIBC=$(gzip -dc "$1" | LC_ALL=C grep -aoE 'GLIBC_2\.(3[5-9]|[4-9][0-9])' | sort -u | xargs || true)

python3 - "$WORK/splunk-soar/install/install_common.py" "$HERE/packages.txt" "$GLIBC" <<'PY'
import ast, re, sys

src = open(sys.argv[1]).read()
have = {l.strip() for l in open(sys.argv[2]) if l.strip() and not l.startswith("#")}
glibc = sys.argv[3].split()
consts = {}
for node in ast.walk(ast.parse(src)):
    if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
        try:
            consts[node.targets[0].id] = ast.literal_eval(node.value)
        except ValueError:
            pass
failed = False

def report(ok, text):
    global failed
    failed |= not ok
    print("[정상]" if ok else "[확인 필요]", text)

minimum = re.search(r'OsFamilyType\.el9: "(9\.\d+)"', src)
report(bool(minimum), f"OS 최소 버전: RHEL {minimum[1]}" if minimum else "OS 최소 버전 설정을 찾지 못했습니다")

try:
    need = set(consts["REQUIRED_RPMS_COMMON"]) | set(consts["REQUIRED_RPMS_PLATFORM_SPECIFIC"]["el-9"])
    missing = sorted(need - have)
    report(not missing, f"packages.txt에 추가할 패키지: {' '.join(missing)}" if missing else f"필수 패키지 {len(need)}개가 packages.txt에 모두 있습니다")
except KeyError:
    report(False, "필수 패키지 목록을 찾지 못했습니다")

newer = [g for g in glibc if g != "GLIBC_2.35"]
report(not newer, f"9.7용 glibc로 부족할 수 있습니다: {' '.join(newer)}" if newer else
       "RHEL 9.6이면 9.7용 glibc가 필요합니다" if glibc else "glibc를 바꿀 필요가 없어 보입니다")
sys.exit(failed)
PY
