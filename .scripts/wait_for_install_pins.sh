#!/bin/sh
set -u

attempts=${PINS_ATTEMPTS:-30}
pause=${PINS_PAUSE:-60}
attempt=1

echo "waiting for the pull request that moves the install pins to the published release: at most $attempts attempts, $pause s apart"
while :; do
  git pull --ff-only --quiet || echo "attempt $attempt of $attempts: git pull failed, so main may be newer than this copy"
  if output=$(uv run python .scripts/check_install_pins.py 2>&1); then
    printf '%s\n' "$output"
    exit 0
  fi
  [ "$attempt" -lt "$attempts" ] || break
  echo "attempt $attempt of $attempts: the install pins check is not green yet"
  attempt=$((attempt + 1))
  sleep "$pause"
done
printf '%s\n' "$output"
exit 1
