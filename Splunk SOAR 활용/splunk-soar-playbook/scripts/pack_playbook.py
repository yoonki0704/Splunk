#!/usr/bin/env python3
"""Pack and unpack Splunk SOAR playbook bundles for REST import/export.

A playbook export is a gzipped TAR holding exactly <name>.py and <name>.json; the
`playbook` field of POST /rest/import_playbook is that archive, base64-encoded.

    # bundle -> base64 payload (round-trip verified before it is printed)
    python3 pack_playbook.py pack my_playbook.py my_playbook.json -o payload.b64

    # inspect what an export or a payload actually contains
    python3 pack_playbook.py unpack export.tgz --outdir ./unpacked
    python3 pack_playbook.py unpack payload.b64 --base64 --outdir ./unpacked

Import with the payload (token in the environment, never on the command line):

    curl -k -H "ph-auth-token: $SOAR_TOKEN" https://$SOAR_HOST/rest/import_playbook \
      -d "{\"playbook\": \"$(cat payload.b64)\", \"scm\": \"local\", \"force\": true}"
"""

import argparse
import base64
import gzip
import io
import json
import os
import sys
import tarfile


def _tar_bytes(py_path, json_path, name):
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as tar:
        for path, arcname in ((py_path, name + ".py"), (json_path, name + ".json")):
            info = tarfile.TarInfo(arcname)
            with open(path, "rb") as handle:
                payload = handle.read()
            info.size = len(payload)
            info.mtime = 0
            info.mode = 0o644
            tar.addfile(info, io.BytesIO(payload))
    return buffer.getvalue()


def pack(args):
    name = args.name or os.path.splitext(os.path.basename(args.py))[0]

    with open(args.json, "r", encoding="utf-8") as handle:
        playbook_json = json.load(handle)
    coa = playbook_json.get("coa")
    if not isinstance(coa, dict):
        sys.exit("{}: no `coa` object; this is not a playbook export".format(args.json))
    for key in ("data", "playbook_type", "python_version", "schema", "version"):
        if key not in coa:
            print("warning: coa is missing `{}`; the import may be rejected".format(key),
                  file=sys.stderr)

    archive = gzip.compress(_tar_bytes(args.py, args.json, name), mtime=0)
    payload = base64.b64encode(archive).decode("ascii")

    members = sorted(tarfile.open(fileobj=io.BytesIO(gzip.decompress(
        base64.b64decode(payload))), mode="r").getnames())
    expected = sorted([name + ".py", name + ".json"])
    if members != expected:
        sys.exit("round-trip check failed: archive holds {}, expected {}".format(members, expected))

    if args.output:
        with open(args.output, "w", encoding="ascii") as handle:
            handle.write(payload)
        print("wrote {} ({} bytes base64, members: {})".format(
            args.output, len(payload), ", ".join(members)))
    else:
        print(payload)


def unpack(args):
    with open(args.path, "rb") as handle:
        raw = handle.read()
    if args.base64:
        raw = base64.b64decode(raw)
    try:
        raw = gzip.decompress(raw)
    except OSError:
        pass

    os.makedirs(args.outdir, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r") as tar:
        for member in tar.getmembers():
            if not member.isfile() or member.name.startswith(("/", "..")) or "/" in member.name:
                print("skipping unexpected member {}".format(member.name), file=sys.stderr)
                continue
            extracted = tar.extractfile(member)
            if extracted is None:
                continue
            destination = os.path.join(args.outdir, os.path.basename(member.name))
            with open(destination, "wb") as out:
                out.write(extracted.read())
            print("{} ({} bytes)".format(destination, member.size))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    pack_parser = sub.add_parser("pack")
    pack_parser.add_argument("py")
    pack_parser.add_argument("json")
    pack_parser.add_argument("--name", help="playbook name inside the archive (default: the .py stem)")
    pack_parser.add_argument("-o", "--output")
    pack_parser.set_defaults(func=pack)

    unpack_parser = sub.add_parser("unpack")
    unpack_parser.add_argument("path")
    unpack_parser.add_argument("--base64", action="store_true")
    unpack_parser.add_argument("--outdir", default="./unpacked")
    unpack_parser.set_defaults(func=unpack)

    args = parser.parse_args(argv)
    args.func(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
