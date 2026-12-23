#!/bin/sh
# Run from a trusted DevNado checkout, passing an untrusted Python repository snapshot.
set -eu
[ "$#" -eq 1 ] || { echo "Usage: sh validate.sh /path/to/repository" >&2; exit 2; }
root=$(realpath -- "$1")
[ -d "$root" ] && [ "$root" != / ] || exit 2
case "$root" in
  *,*) echo "Repository path must not contain commas" >&2; exit 2 ;;
esac
# Do not mount credentials, the Docker socket, or the operator's home.
# Use the locally built and security-scanned DevNado image.
name="devnado-validation-$(cat /proc/sys/kernel/random/uuid)"
cleanup() { docker rm -f "$name" >/dev/null 2>&1 || true; }
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
timeout --kill-after=10s 180s docker run --name "$name" --rm --pull never \
  --network none --read-only --cap-drop ALL \
  --security-opt no-new-privileges --memory 256m --cpus 1 --pids-limit 32 \
  --user 10001:10001 --tmpfs /tmp:mode=1777,size=64m,nosuid,nodev \
  --mount "type=bind,source=$root,target=/source,readonly" \
  --workdir /source --env PYTHONDONTWRITEBYTECODE=1 \
  devnado:validation python -c 'import unittest; suite=unittest.defaultTestLoader.discover("/source/tests"); assert suite.countTestCases()>0, "No tests discovered"; raise SystemExit(not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful())'
