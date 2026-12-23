#!/usr/bin/env bash
# Правило каталога: изменил файлы плагина — подними его номер версии, иначе правка не дойдёт до пользователей
# (Claude обновляет плагин только при новом номере, и сам плагин сверяет с GitHub именно номер).
# Сравнивает каждый плагин из plugins/ с тем, что уже лежит в GitHub.
#   bash scripts/check-versions.sh [с чем сравнивать, по умолчанию origin/main] [что проверять]
# «Что проверять» — коммит (так вызывает .githooks/pre-push: проверяется то, что уходит в GitHub); не задан —
# рабочая папка вместе с незакоммиченными правками.
# Код выхода 1 — есть плагин с правками и прежним номером.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
BASE=${1:-origin/main}
REV=${2:-}
git rev-parse --verify --quiet "${BASE}^{commit}" >/dev/null || { echo "нет «${BASE}» — сначала git fetch"; exit 2; }
# Номер версии из plugin.json на входе; нет файла или номера — пустая строка.
version() {
  python3 -c 'import json, sys
try:
    print(json.load(sys.stdin).get("version") or "")
except (ValueError, AttributeError):
    print("")'
}
# Файл проверяемого состояния: из коммита REV или из рабочей папки.
content() { if [ -n "$REV" ]; then git show "$REV:$1" 2>/dev/null; else cat "$1" 2>/dev/null; fi; }
changed() { if [ -n "$REV" ]; then ! git diff --quiet "$BASE" "$REV" -- "$1"; else ! git diff --quiet "$BASE" -- "$1"; fi; }
dirs() {
  if [ -n "$REV" ]; then git ls-tree -d --name-only "$REV" plugins/; else for d in plugins/*/; do echo "${d%/}"; done; fi
}
NUMBER='^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$'
bad=0
while IFS= read -r dir; do
  json=$dir/.claude-plugin/plugin.json
  now=$(content "$json" | version || true)
  [[ $now =~ $NUMBER ]] || { echo "✗ $dir: в $json версия «${now}» — нужен номер вида 1.2.3"; bad=1; continue; }
  if ! changed "$dir"; then
    echo "✓ $dir $now — без правок"
    continue
  fi
  was=$(git show "$BASE:$json" 2>/dev/null | version || true)
  if [ -z "$was" ]; then
    echo "✓ $dir $now — в «${BASE}» этого плагина с номером ещё нет"
  elif [ "$was" = "$now" ]; then
    echo "✗ $dir: файлы изменены, а версия прежняя ($now) — поднимите version в $json"
    bad=1
  elif [ "$(printf '%s\n%s\n' "$was" "$now" | sort -t. -k1,1n -k2,2n -k3,3n | tail -1)" != "$now" ]; then
    echo "✗ $dir: версия $now меньше прежней $was"
    bad=1
  else
    echo "✓ $dir $was → $now"
  fi
done < <(dirs)
exit $bad
