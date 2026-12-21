#!/usr/bin/env bash
# Проверка плагина «TEZTAP: поиск вопросов»: хук save-key.sh и JSON-файлы плагина.
# Запуск: bash plugins/question-search/tests/check.sh — без зависимостей, кроме sh/bash и
# стандартных утилит; JSON проверяется через jq или python3, если они есть.
# Хук запускается через `sh`, как в hooks.json; другой оболочкой — HOOK_SHELL=dash bash …/check.sh.
set -u

PLUGIN_ROOT=$(cd "$(dirname "$0")/.." && pwd)
REPO_ROOT=$(cd "$PLUGIN_ROOT/../.." && pwd)
HOOK="$PLUGIN_ROOT/hooks/save-key.sh"
HOOK_SHELL=${HOOK_SHELL:-sh}

KEY_A=abcdefghijklmnopqrstuvwxyz_ABCDEFGHIJ-0123456789
KEY_B=ZYXWVUTSRQPONMLKJIHGFEDCBA-9876543210_zz
KEY_20=aaaaaaaaaaaaaaaaaaaa
KEY_19=aaaaaaaaaaaaaaaaaaa

FAILED=0
PASSED=0
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT

ok() { PASSED=$((PASSED + 1)); printf 'ok   %s\n' "$1"; }
fail() { FAILED=$((FAILED + 1)); printf 'FAIL %s\n' "$1"; [ $# -gt 1 ] && printf '     %s\n' "$2"; }

# Права файла восьмерично: GNU stat (-c) или BSD stat (-f).
mode() { stat -c %a "$1" 2>/dev/null || stat -f %Lp "$1"; }
inode() { ls -di "$1" | awk '{print $1}'; }

# Новый временный HOME; $1 — необязательный суффикс имени (для пробела в пути).
new_home() {
  local home
  home="$WORK/home$1.$RANDOM$RANDOM"
  mkdir -p "$home"
  printf '%s' "$home"
}

# run_hook HOME [значение ключа] — без второго аргумента переменной нет вовсе.
# Пишет stdout/stderr хука в $WORK/out и $WORK/err, код выхода — в RC. Окружение чистое,
# umask мягкий: хук обязан выставить права сам.
run_hook() {
  local home=$1
  if [ $# -ge 2 ]; then
    (umask 022; env -i PATH="$PATH" HOME="$home" CLAUDE_PLUGIN_OPTION_API_KEY="$2" \
      "$HOOK_SHELL" "$HOOK" >"$WORK/out" 2>"$WORK/err")
  else
    (umask 022; env -i PATH="$PATH" HOME="$home" "$HOOK_SHELL" "$HOOK" >"$WORK/out" 2>"$WORK/err")
  fi
  RC=$?
}

# Хук завершился с 0 и ничего не напечатал ни в stdout, ни в stderr.
expect_quiet() {
  local name=$1
  if [ "$RC" -ne 0 ]; then fail "$name: код выхода $RC"; return 1; fi
  if [ -s "$WORK/out" ]; then fail "$name: хук печатает в stdout" "$(head -c 200 "$WORK/out")"; return 1; fi
  if [ -s "$WORK/err" ]; then fail "$name: хук печатает в stderr" "$(head -c 200 "$WORK/err")"; return 1; fi
  return 0
}

# Файл ключа ровно «X-Editor-Key: <ключ>\n», файл 600, папка 700, лишних файлов нет.
expect_key_file() {
  local name=$1 home=$2 key=$3
  local dir="$home/.teztap" file="$home/.teztap/question-search.header"
  local want
  want=$(printf 'X-Editor-Key: %s\n_' "$key")
  if [ ! -f "$file" ]; then fail "$name: нет файла $file"; return; fi
  local got
  got=$(cat "$file"; printf _)
  if [ "$got" != "$want" ]; then fail "$name: содержимое файла" "$(od -c "$file" | head -3)"; return; fi
  if [ "$(mode "$file")" != 600 ]; then fail "$name: права файла $(mode "$file"), нужно 600"; return; fi
  if [ "$(mode "$dir")" != 700 ]; then fail "$name: права папки $(mode "$dir"), нужно 700"; return; fi
  local extra
  extra=$(ls -A "$dir" | grep -v '^question-search\.header$')
  if [ -n "$extra" ]; then fail "$name: в папке остались файлы" "$extra"; return; fi
  ok "$name"
}

# Файл не тронут: то же содержимое, те же права, тот же inode, лишних файлов нет.
snapshot() { printf '%s|%s|%s' "$(cat "$1"; printf _)" "$(mode "$1")" "$(inode "$1")"; }
expect_unchanged() {
  local name=$1 home=$2 before=$3
  local file="$home/.teztap/question-search.header"
  if [ "$(snapshot "$file")" != "$before" ]; then fail "$name: файл изменён"; return; fi
  local extra
  extra=$(ls -A "$home/.teztap" | grep -v '^question-search\.header$')
  if [ -n "$extra" ]; then fail "$name: в папке остались файлы" "$extra"; return; fi
  ok "$name"
}

# Дом с уже записанным ключом KEY_A — файл готовит сам тест, не хук.
home_with_key() {
  local home
  home=$(new_home "$1")
  mkdir -m 700 "$home/.teztap"
  (umask 077; printf 'X-Editor-Key: %s\n' "$KEY_A" >"$home/.teztap/question-search.header")
  printf '%s' "$home"
}

# --- хук ----------------------------------------------------------------------------------

if [ ! -f "$HOOK" ]; then
  fail "хук есть: $HOOK"
else
  # 1. Верный ключ: файл, права, тишина.
  home=$(new_home "")
  run_hook "$home" "$KEY_A"
  expect_quiet "верный ключ — тихо" && expect_key_file "верный ключ — файл и права" "$home" "$KEY_A"

  # 2. Ровно 20 знаков — подходит, 19 — нет.
  home=$(new_home "")
  run_hook "$home" "$KEY_20"
  expect_quiet "20 знаков — тихо" && expect_key_file "20 знаков — записан" "$home" "$KEY_20"
  home=$(new_home "")
  run_hook "$home" "$KEY_19"
  if expect_quiet "19 знаков — тихо"; then
    if [ -e "$home/.teztap" ]; then fail "19 знаков — ничего не создаётся"; else ok "19 знаков — ничего не создаётся"; fi
  fi

  # 3. Переменной нет / пустая — ни файла, ни папки.
  for case_name in "нет переменной" "пустая переменная"; do
    home=$(new_home "")
    if [ "$case_name" = "нет переменной" ]; then run_hook "$home"; else run_hook "$home" ""; fi
    if expect_quiet "$case_name — тихо"; then
      if [ -e "$home/.teztap" ]; then fail "$case_name — ничего не создаётся"; else ok "$case_name — ничего не создаётся"; fi
    fi
  done

  # 4. Есть файл с ключом; запуск без ключа и с ключом неверного вида его не меняет.
  home=$(home_with_key "")
  before=$(snapshot "$home/.teztap/question-search.header")
  run_hook "$home"
  expect_quiet "нет переменной, файл есть — тихо" && expect_unchanged "нет переменной — файл не тронут" "$home" "$before"
  run_hook "$home" ""
  expect_quiet "пустая переменная, файл есть — тихо" && expect_unchanged "пустая переменная — файл не тронут" "$home" "$before"
  bad_keys=(
    "$KEY_19"
    "abcdefghijklmnopqrstuvwxyz\$HOME1234"
    "abcdefghij klmnopqrstuvwxyz"
    "abcdefghij"$'\n'"klmnopqrstuvwxyz"
    "abcdefghij"$'\r'"klmnopqrstuvwxyz"
    "абвгдеёжзийклмнопрстуфх"
    "abcdefghijklmnopqrst:uvwxyz"
    "abcdefghijklmnopqrst/uvwxyz"
    "abcdefghijklmnopqrst"$'\t'"uv"
    "   "
  )
  for i in "${!bad_keys[@]}"; do
    home=$(home_with_key "")
    before=$(snapshot "$home/.teztap/question-search.header")
    run_hook "$home" "${bad_keys[$i]}"
    expect_quiet "неверный вид #$i — тихо" && expect_unchanged "неверный вид #$i — файл не тронут" "$home" "$before"
  done

  # 5. Пробелы и переводы строк по краям — след копирования: обрезаются, ключ пишется чистым.
  for value in "$KEY_B"$'\n' "  $KEY_B  " $'\t'"$KEY_B"$'\r\n' $'\n'"$KEY_B"$'\n\n'; do
    home=$(new_home "")
    run_hook "$home" "$value"
    expect_quiet "края с пробелами — тихо" && expect_key_file "края с пробелами — обрезаны" "$home" "$KEY_B"
  done

  # 6. Новый верный ключ заменяет старый переименованием (новый inode), без хвостов.
  home=$(home_with_key "")
  old_inode=$(inode "$home/.teztap/question-search.header")
  run_hook "$home" "$KEY_B"
  if expect_quiet "замена ключа — тихо"; then
    expect_key_file "замена ключа — новый ключ" "$home" "$KEY_B"
    if [ "$(inode "$home/.teztap/question-search.header")" = "$old_inode" ]; then
      fail "замена ключа — файл заменён переименованием (inode тот же: писали поверх)"
    else
      ok "замена ключа — файл заменён переименованием"
    fi
  fi

  # 7. Папка уже была с правами 755, файл — 644: права становятся 700 и 600.
  home=$(new_home "")
  mkdir -m 755 "$home/.teztap"
  printf 'old\n' >"$home/.teztap/question-search.header"
  chmod 644 "$home/.teztap/question-search.header"
  run_hook "$home" "$KEY_A"
  expect_quiet "права 755/644 — тихо" && expect_key_file "права 755/644 — исправлены" "$home" "$KEY_A"

  # 8. Пробел в пути домашней папки.
  home=$(new_home " с пробелом")
  run_hook "$home" "$KEY_A"
  expect_quiet "пробел в HOME — тихо" && expect_key_file "пробел в HOME — файл записан" "$home" "$KEY_A"

  # 9. Писать некуда (~/.teztap — обычный файл): сессия не ломается — код 0, stdout пуст.
  home=$(new_home "")
  printf 'x' >"$home/.teztap"
  run_hook "$home" "$KEY_A"
  if [ "$RC" -ne 0 ]; then fail "писать некуда — код выхода $RC"
  elif [ -s "$WORK/out" ]; then fail "писать некуда — хук печатает в stdout"
  elif grep -q "$KEY_A" "$WORK/err"; then fail "писать некуда — ключ в stderr"
  else ok "писать некуда — код 0, stdout пуст, ключа в выводе нет"
  fi

  # 10. HOME не задан — код 0, тишина.
  (umask 022; env -i PATH="$PATH" CLAUDE_PLUGIN_OPTION_API_KEY="$KEY_A" "$HOOK_SHELL" "$HOOK" >"$WORK/out" 2>"$WORK/err")
  RC=$?
  expect_quiet "HOME не задан — тихо" && ok "HOME не задан — код 0"
fi

# --- JSON ---------------------------------------------------------------------------------

# Разбор JSON — jq или python3; без обеих утилит проверка пропускается (код 2).
if command -v jq >/dev/null 2>&1; then
  json_valid() { jq empty "$1" >/dev/null 2>&1; }
elif command -v python3 >/dev/null 2>&1; then
  json_valid() { python3 -m json.tool "$1" >/dev/null 2>&1; }
else
  json_valid() { return 2; }
fi

PLUGIN_JSON="$PLUGIN_ROOT/.claude-plugin/plugin.json"
HOOKS_JSON="$PLUGIN_ROOT/hooks/hooks.json"
MARKET_JSON="$REPO_ROOT/.claude-plugin/marketplace.json"

for file in "$PLUGIN_JSON" "$HOOKS_JSON" "$MARKET_JSON"; do
  if [ ! -f "$file" ]; then fail "JSON: нет файла ${file#"$REPO_ROOT"/}"; continue; fi
  json_valid "$file"
  case $? in
    0) ok "JSON: ${file#"$REPO_ROOT"/}" ;;
    2) printf 'skip JSON: нет jq и python3 (%s)\n' "${file#"$REPO_ROOT"/}" ;;
    *) fail "JSON: ${file#"$REPO_ROOT"/}" ;;
  esac
done

# Значения полей — только через jq (python3 для этого не нужен: проверки дублирует
# `claude plugin validate`).
if command -v jq >/dev/null 2>&1; then
  check_value() {
    local name=$1 file=$2 expr=$3 want=$4 got
    got=$(jq -r "$expr" "$file" 2>/dev/null)
    if [ "$got" = "$want" ]; then ok "$name"; else fail "$name" "получено: $got"; fi
  }
  check_value "plugin.json: имя" "$PLUGIN_JSON" '.name' "teztap-question-search"
  check_value "plugin.json: ключ — строка, обязательный, скрытый" "$PLUGIN_JSON" \
    '.userConfig.api_key | "\(.type) \(.required) \(.sensitive)"' "string true true"
  check_value "hooks.json: SessionStart запускает save-key.sh" "$HOOKS_JSON" \
    '[.hooks.SessionStart[].hooks[].command | test("save-key\\.sh")] | any' "true"
  check_value "marketplace.json: второй плагин" "$MARKET_JSON" \
    '.plugins[] | select(.name == "teztap-question-search") | .source' "./plugins/question-search"
fi

printf '\n%d ok, %d failed\n' "$PASSED" "$FAILED"
[ "$FAILED" -eq 0 ]
