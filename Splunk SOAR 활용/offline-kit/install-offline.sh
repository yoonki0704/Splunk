#!/bin/bash
# Splunk SOAR 필수 패키지 오프라인 설치 (대상 서버에서 root로 실행)
set -euo pipefail
export LC_ALL=C

usage() {
    cat <<'EOF'
사용법: sudo ./install-offline.sh [옵션]
  --check       바뀔 내용만 보여주고 설치하지 않음
  --with-glibc  RHEL 9.7 미만 서버의 glibc를 번들에 든 버전으로 올림
  --yes         확인 질문 없이 진행
EOF
}

CHECK=0 WITH_GLIBC=0 YES=0
while [ $# -gt 0 ]; do
    case "$1" in
        --check) CHECK=1 ;;
        --with-glibc) WITH_GLIBC=1 ;;
        --yes) YES=1 ;;
        -h|--help) usage; exit 0 ;;
        *) echo "알 수 없는 옵션: $1" >&2; usage; exit 2 ;;
    esac
    shift
done

die() { echo "오류: $*" >&2; exit 1; }

[ "$(id -u)" = 0 ] || die "root로 실행하세요."
cd "$(dirname "$0")"
HERE=$PWD

TARGET=$(cat TARGET)
CURRENT=$(grep -oE '[0-9]+\.[0-9]+' /etc/redhat-release | head -1)
[ "$CURRENT" = "$TARGET" ] || die "이 번들은 RHEL $TARGET용인데 이 서버는 $CURRENT입니다."

echo "== 파일 무결성 검사"
sha256sum --quiet -c SHA256SUMS || die "손상되거나 바뀐 파일이 있습니다. 번들을 다시 복사하세요."

WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
mkdir "$WORK/repos"
for d in rpms glibc; do
    [ -d "$d" ] || continue
    printf '[soar-%s]\nname=soar-%s\nbaseurl=file://%s\nenabled=1\ngpgcheck=1\ngpgkey=file://%s\n\n' \
        "$d" "$d" "$HERE/$d" "$HERE/keys/RPM-GPG-KEY" >> "$WORK/repos/soar.repo"
done

DNF=(dnf --setopt=reposdir="$WORK/repos" --setopt=cachedir="$WORK/cache"
     --setopt=install_weak_deps=False --disableplugin=subscription-manager)

# run_dnf <허용할 삭제 패키지 정규식> <dnf 인자...>
# 삭제가 예상 범위를 벗어나면 아무것도 바꾸지 않고 멈춘다.
run_dnf() {
    local allowed=$1; shift
    local plan="$WORK/plan" bad
    "${DNF[@]}" --assumeno "$@" > "$plan" 2>&1 || true
    if ! grep -q '^Transaction Summary' "$plan"; then
        cat "$plan"
        grep -q 'Nothing to do' "$plan" && return 0
        die "의존성을 맞출 수 없습니다. 위 내용과 'rpm -qa' 결과를 확인하세요."
    fi
    sed -n '/^Dependencies resolved/,/^Total/p' "$plan"
    bad=$(awk '/^Removing/{r=1;next} /^[A-Z=]/{r=0} r&&NF>=4{print $1}' "$plan" | grep -Evx "$allowed" || true)
    [ -z "$bad" ] || die "기존 패키지가 삭제될 수 있어 중단했습니다: $(echo $bad)"
    [ $CHECK = 0 ] || return 0
    if [ $YES = 0 ]; then
        read -r -p "위 내용대로 진행할까요? [y/N] " answer
        [[ $answer =~ ^[Yy]$ ]] || die "사용자가 취소했습니다."
    fi
    "${DNF[@]}" -y "$@"
}

missing_packages() {
    local p
    grep -Ev '^\s*(#|$)' packages.txt | while read -r p; do
        rpm -q "$p" >/dev/null 2>&1 || echo "$p"
    done
}

echo "== 필수 패키지"
mapfile -t MISSING < <(missing_packages)
if [ ${#MISSING[@]} -eq 0 ]; then
    echo "모두 설치되어 있습니다."
else
    echo "빠진 패키지: ${MISSING[*]}"
    # libcurl은 libcurl-minimal과 함께 설치할 수 없어 교체된다.
    run_dnf 'libcurl-minimal' --disablerepo=soar-glibc --allowerasing install "${MISSING[@]}"
fi

echo "== glibc"
NEED_REBOOT=0
if grep -q _dl_find_object /lib64/libc.so.6; then
    echo "SOAR 실행에 필요한 기능이 있습니다: $(rpm -q glibc)"
elif [ $WITH_GLIBC = 1 ]; then
    [ -d glibc ] || die "번들에 glibc가 없습니다."
    mapfile -t GLIBC < <(rpm -qa --qf '%{NAME}\n' 'glibc*' libnsl | sort -u)
    run_dnf 'none' --disablerepo=soar-rpms upgrade "${GLIBC[@]}"
    NEED_REBOOT=1
else
    echo "주의: 현재 $(rpm -q glibc)에서는 SOAR 8.8.1이 실행되지 않습니다."
    echo "      서버 소유자의 승인을 받은 뒤 --with-glibc를 붙여 다시 실행하세요."
fi

[ $CHECK = 0 ] || { echo; echo "확인만 했고 바뀐 것은 없습니다."; exit 0; }

mapfile -t MISSING < <(missing_packages)
[ ${#MISSING[@]} -eq 0 ] || die "아직 빠진 패키지가 있습니다: ${MISSING[*]}"

# 꺼져 있으면 soar-prepare-system이 yum update나 외부 NTP 접속을 시도해 폐쇄망에서 실패한다.
echo "== 서비스 시작"
systemctl enable --now crond chronyd sysstat

echo
echo "완료: 필수 패키지가 모두 설치되었습니다. ($(cat /etc/redhat-release))"
[ $NEED_REBOOT = 0 ] || echo "glibc가 바뀌었으니 SOAR를 설치하기 전에 재부팅하세요."
