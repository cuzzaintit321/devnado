#!/bin/sh
# Run from a trusted DevNado checkout, passing an untrusted Python repository snapshot.
set -eu
[ "$#" -eq 1 ] || { echo "Usage: sh validate.sh /path/to/repository" >&2; exit 2; }
root=$(realpath -- "$1")
[ -d "$root" ] && [ "$root" != / ] || exit 2
# Do not mount credentials, the Docker socket, or the operator's home.
# Use the locally built and security-scanned DevNado image.
timeout --kill-after=10s 180s docker run --rm --pull never \
  --network none --read-only --cap-drop ALL \
  --security-opt no-new-privileges --memory 256m --cpus 1 --pids-limit 32 \
  --user 10001:10001 --tmpfs /tmp:mode=1777,size=64m \
  --mount "type=bind,source=$root,target=/source,readonly" \
  --workdir /source --env PYTHONDONTWRITEBYTECODE=1 \
  devnado:validation python -m unittest discover -s /source/tests -v
