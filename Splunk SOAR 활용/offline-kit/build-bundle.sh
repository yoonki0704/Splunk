#!/bin/bash
# Splunk SOAR 오프라인 RPM 번들 생성 (인터넷이 되는 RHEL 9 서버에서 root로 실행)
set -euo pipefail

TARGET=9.6
GLIBC_FROM=9.7
SOURCE=""
GLIBC_SOURCE=""
GPGKEY=/etc/pki/rpm-gpg/RPM-GPG-KEY-redhat-release
SOAR_TGZ=""
OUT=""

usage() {
    cat <<'EOF'
사용법: sudo ./build-bundle.sh [옵션]
  --target 9.6            설치할 서버의 RHEL 버전 (기본 9.6)
  --glibc-from 9.7        9.7 미만 서버에 넣을 glibc의 RHEL 버전 (기본 9.7)
  --source 경로|URL       RPM을 가져올 곳. 생략하면 이 서버에 등록된 RHEL 저장소 사용
                          예: RHEL 9.6 DVD를 마운트한 /mnt/rhel96
  --glibc-source 경로|URL glibc를 가져올 곳. 예: RHEL 9.7 DVD를 마운트한 /mnt/rhel97
  --gpgkey 파일           RPM 서명 공개키 (기본: Red Hat 키)
  --soar-tgz 파일         SOAR 설치 파일도 번들에 포함
  --out 디렉터리          결과 위치 (기본: ./soar-offline-el<버전>)
EOF
}

while [ $# -gt 0 ]; do
    case "$1" in
        --target) TARGET=$2; shift 2 ;;
        --glibc-from) GLIBC_FROM=$2; shift 2 ;;
        --source) SOURCE=$2; shift 2 ;;
        --glibc-source) GLIBC_SOURCE=$2; shift 2 ;;
        --gpgkey) GPGKEY=$2; shift 2 ;;
        --soar-tgz) SOAR_TGZ=$2; shift 2 ;;
        --out) OUT=$2; shift 2 ;;
        -h|--help) usage; exit 0 ;;
        *) echo "알 수 없는 옵션: $1" >&2; usage; exit 2 ;;
    esac
done

die() { echo "오류: $*" >&2; exit 1; }

[ "$(id -u)" = 0 ] || die "root로 실행하세요."
[[ $TARGET =~ ^9\.[0-9]+$ ]] || die "--target은 9.6 형식이어야 합니다."
[ -f "$GPGKEY" ] || die "서명 키가 없습니다: $GPGKEY"
[ -z "$SOAR_TGZ" ] || [ -f "$SOAR_TGZ" ] || die "SOAR 설치 파일이 없습니다: $SOAR_TGZ"

HERE=$(cd "$(dirname "$0")" && pwd)
OUT=${OUT:-$PWD/soar-offline-el$TARGET}
[ ! -e "$OUT" ] || die "이미 있습니다: $OUT (지우거나 --out으로 다른 위치를 지정하세요)"

NEED_GLIBC=0
[ "${TARGET#9.}" -ge 7 ] || NEED_GLIBC=1
if [ $NEED_GLIBC = 1 ] && [ -n "$SOURCE" ] && [ -z "$GLIBC_SOURCE" ]; then
    die "$TARGET 대상은 9.7 이상의 glibc가 필요합니다. --glibc-source도 지정하세요."
fi

WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT

repo_url() {
    local src=$1 name=$2 path
    [[ $src == *://* ]] || src="file://$(readlink -e "$src")"
    for path in "$src/$name" "$src/$name/x86_64/os"; do
        if curl -fsS -o /dev/null "$path/repodata/repomd.xml" 2>/dev/null; then
            echo "$path"
            return
        fi
    done
    die "저장소를 찾을 수 없습니다: $src/$name"
}

# 소스가 비어 있으면 서버에 등록된 저장소를, 있으면 그 소스를 가리키는 저장소 설정 위치를 출력한다.
repo_dir() {
    local src=$1 repos name url
    [ -n "$src" ] || { echo /etc/yum.repos.d; return; }
    repos=$(mktemp -d -p "$WORK")
    for name in BaseOS AppStream; do
        url=$(repo_url "$src" "$name")
        printf '[%s]\nname=%s\nbaseurl=%s\nenabled=1\ngpgcheck=1\ngpgkey=file://%s\n\n' \
            "bundle-$name" "$name" "$url" "$GPGKEY" >> "$repos/bundle.repo"
    done
    echo "$repos"
}

if ! command -v createrepo_c >/dev/null || ! dnf download --help >/dev/null 2>&1; then
    TOOL_REPOS=$(repo_dir "$SOURCE")
    dnf install -y --setopt=reposdir="$TOOL_REPOS" createrepo_c dnf-plugins-core
fi

# fetch <릴리스> <소스 또는 빈 값> <저장 위치> <패키지...>
# 빈 installroot 기준으로 계산하므로, 이 서버에 이미 깔린 의존성도 빠짐없이 받는다.
fetch() {
    local rel=$1 src=$2 dest=$3; shift 3
    local root repos
    root=$(mktemp -d -p "$WORK")
    repos=$(repo_dir "$src")
    mkdir -p "$dest"
    dnf download --resolve --alldeps --destdir "$dest" \
        --installroot "$root" --releasever "$rel" \
        --setopt=reposdir="$repos" --setopt=varsdir=/etc/dnf/vars \
        --setopt=install_weak_deps=False --exclude='*.i686' "$@"
}

mapfile -t PKGS < <(grep -Ev '^\s*(#|$)' "$HERE/packages.txt")

echo "== RHEL $TARGET 패키지와 의존성 다운로드"
fetch "$TARGET" "$SOURCE" "$OUT/rpms" "${PKGS[@]}"
# 대상 서버의 OS 식별 패키지는 절대 건드리지 않도록 번들에서 뺀다.
rm -f "$OUT"/rpms/{redhat,rocky,almalinux,centos-stream}-{release,repos,gpg-keys}-*.rpm

if [ $NEED_GLIBC = 1 ]; then
    echo "== RHEL $GLIBC_FROM glibc 다운로드"
    fetch "$GLIBC_FROM" "$GLIBC_SOURCE" "$WORK/glibc" \
        glibc glibc-common glibc-minimal-langpack glibc-langpack-en glibc-langpack-ko \
        glibc-all-langpacks glibc-gconv-extra glibc-devel glibc-headers libnsl
    mkdir -p "$OUT/glibc"
    cp "$WORK"/glibc/{glibc,libnsl}-*.rpm "$OUT/glibc/"
fi

echo "== 서명 검사"
mkdir -p "$OUT/keys" "$WORK/rpmdb"
cp "$GPGKEY" "$OUT/keys/RPM-GPG-KEY"
rpm --dbpath "$WORK/rpmdb" --import "$GPGKEY"
find "$OUT" -name '*.rpm' -print0 |
    xargs -0 rpm --dbpath "$WORK/rpmdb" --define '_pkgverify_level all' -K > "$WORK/sig" ||
    { grep -v 'signatures OK' "$WORK/sig" >&2; die "서명 검사에 실패한 RPM이 있습니다."; }

for d in rpms glibc; do
    [ ! -d "$OUT/$d" ] || createrepo_c -q "$OUT/$d"
done

cp "$HERE"/{install-offline.sh,check-soar.sh,packages.txt,README.md} "$OUT/"
chmod +x "$OUT"/{install-offline,check-soar}.sh
echo "$TARGET" > "$OUT/TARGET"
if [ -n "$SOAR_TGZ" ]; then
    mkdir -p "$OUT/soar"
    cp "$SOAR_TGZ" "$OUT/soar/"
fi

(cd "$OUT" && find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS)
tar -C "$(dirname "$OUT")" -cf "$OUT.tar" "$(basename "$OUT")"
(cd "$(dirname "$OUT")" && sha256sum "$(basename "$OUT").tar" > "$OUT.tar.sha256")

echo
echo "완료: $OUT.tar ($(du -h "$OUT.tar" | cut -f1), RPM $(find "$OUT" -name '*.rpm' | wc -l)개)"
