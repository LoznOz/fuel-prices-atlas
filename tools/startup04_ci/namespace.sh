#!/bin/sh
# Proposal: ephemeral GitHub runner only. No host firewall or existing ACL repair.
set -eu
uid="$1"; gid="$2"; python="$3"; root="$4"; role="$5"; evidence="$6"
test "$uid" -ne 0
ip link set lo up
home="$("$python" -I -B "$root/tools/startup04_ci/ci_home.py" "$uid" "$gid")"
lib="$(dirname "$(dirname "$python")")/lib"
exec setpriv --reuid="$uid" --regid="$gid" --init-groups --no-new-privs --bounding-set=-all --inh-caps=-all --ambient-caps=-all \
  env -i HOME="$home" PATH=/usr/bin:/bin LD_LIBRARY_PATH="$lib" PYTHONDONTWRITEBYTECODE=1 \
  "$python" -I -B "$root/tools/startup04_ci/run_linux.py" --root "$root" --role "$role" --home "$home" --evidence "$evidence"
