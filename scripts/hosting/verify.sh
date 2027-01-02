#!/bin/bash
set -eu
export SYSTEMD_COLORS=0
trap 'systemctl --force --force poweroff' EXIT
test "$(cat /proc/1/comm)" = systemd
health() {
  for i in $(seq 1 100); do
    if (exec 3<>/dev/tcp/127.0.0.1/8000 && printf 'GET /health/ HTTP/1.0\r\nHost: localhost\r\n\r\n' >&3 && read -r -t 8 reply <&3 && [[ "$reply" == HTTP/*" 200 "* ]]) 2>/dev/null; then return; fi
    if [ "$i" = 15 ]; then journalctl --no-pager -u "$1" -n 10; fi
    sleep 1
  done
  journalctl --no-pager -u "$1" -n 20
  return 1
}
for app in demo node; do
  echo "Starting $app"
  systemctl start "$app"
  health "$app"
  before=$(systemctl show "$app" -p MainPID --value)
  echo "Restarting $app PID $before"
  systemctl restart "$app"
  health "$app"
  after=$(systemctl show "$app" -p MainPID --value)
  test "$before" -gt 1
  test "$after" -gt 1
  test "$before" != "$after"
  test "$(stat -c %U /proc/$after)" = storefront
  echo "VERIFIED $app $before -> $after"
  systemctl stop "$app"
done
echo "RESTARTS PASSED"
