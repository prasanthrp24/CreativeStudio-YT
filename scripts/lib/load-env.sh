# shellcheck shell=bash
# Load KEY=VALUE lines from .env without overriding variables already set, so
#   CS_WORKSPACE_DIR=/tmp/x make dev
# wins over .env (the Python settings behave the same way). The file is read as
# data, not run as shell code. Bash 3.2 compatible (macOS).
load_env() {
  local file="${1:-.env}" line key value
  [ -f "$file" ] || return 0
  while IFS= read -r line || [ -n "$line" ]; do
    line="${line%$'\r'}"
    case "$line" in '' | '#'*) continue ;; esac
    key="${line%%=*}"
    [ "$key" != "$line" ] || continue
    case "$key" in [A-Za-z_]*) ;; *) continue ;; esac
    case "$key" in *[!A-Za-z0-9_]*) continue ;; esac
    value="${line#*=}"
    case "$value" in
      \"*\") value="${value#\"}"; value="${value%\"}" ;;
      \'*\') value="${value#\'}"; value="${value%\'}" ;;
    esac
    if [ -z "${!key+x}" ]; then export "$key=$value"; fi
  done < "$file"
}
