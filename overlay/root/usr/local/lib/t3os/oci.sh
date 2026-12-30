# shellcheck shell=bash disable=SC2154 # t3os-firstboot sets user and state
# Steps of t3os-firstboot that only this host has.

# VNC password, services and the desktop MCP server of Claude Code and Codex.
desktop_user() { as_user '/usr/local/lib/t3os/desktop-user local'; }

# Fails if a program is not for ARM64, and records the versions.
verify() {
  local file kind wrong=0
  for file in /usr/bin/google-chrome-stable /opt/google/chrome/chrome /usr/bin/Xvnc /usr/bin/openbox /usr/bin/tailscale \
    "/home/$user"/.local/bin/*; do
    kind=$(file -bL "$file")
    if [[ $kind == *ELF* && $kind != *aarch64* ]]; then
      echo "$file is not for ARM64: $kind"
      wrong=1
    fi
  done
  ((!wrong)) || return 1
  as_user 'for tool in t3 claude codex node uv google-chrome; do
    printf "%s " "$tool"; "$tool" --version | head -n 1
  done' >"$state/versions.txt"
  dpkg-query -W tailscale tigervnc-standalone-server openbox >>"$state/versions.txt"
  cat "$state/versions.txt"
}
