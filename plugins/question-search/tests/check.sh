#!/usr/bin/env bash
# Проверка плагина «TEZTAP: поиск вопросов»: хук save-key.sh, JSON-файлы плагина и текст скилла.
# Запуск: bash plugins/question-search/tests/check.sh — нужен bash (3.2 и новее) и стандартные утилиты;
# JSON проверяется через jq или python3, если они есть. Сам хук запускается через `sh`, как в hooks.json;
# другой оболочкой — HOOK_SHELL=dash bash …/check.sh. Словарь паспортов сверяется с ядром, если задан
# TEZTAP_CORE_DIR=<папка ядра>.
if [ -z "${BASH_VERSION-}" ] || case ":${SHELLOPTS-}:" in *:posix:*) true ;; *) false ;; esac; then
  echo "check.sh: нужен bash — запуск: bash plugins/question-search/tests/check.sh" >&2
  exit 2
fi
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

# Файл ключа ровно «Authorization: Bearer <ключ>\n», файл 600, папка 700, лишних файлов нет.
expect_key_file() {
  local name=$1 home=$2 key=$3
  local dir="$home/.teztap" file="$home/.teztap/question-search.header"
  local want
  want=$(printf 'Authorization: Bearer %s\n_' "$key")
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
  (umask 077; printf 'Authorization: Bearer %s\n' "$KEY_A" >"$home/.teztap/question-search.header")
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

  # 11. На месте файла ключа — папка: ничего не пишем (mv положил бы ключ внутрь неё).
  home=$(new_home "")
  mkdir -m 700 "$home/.teztap" "$home/.teztap/question-search.header"
  run_hook "$home" "$KEY_A"
  if expect_quiet "файл ключа — папка: тихо"; then
    if [ -d "$home/.teztap/question-search.header" ] && [ -z "$(ls -A "$home/.teztap/question-search.header")" ] &&
      [ "$(ls -A "$home/.teztap")" = question-search.header ]; then
      ok "файл ключа — папка: ничего не записано"
    else
      fail "файл ключа — папка: что-то записано" "$(ls -AR "$home/.teztap")"
    fi
  fi

  # 12. ~/.teztap — ссылка на чужую папку: ничего не пишем и права цели не меняем.
  home=$(new_home "")
  mkdir -m 755 "$home/elsewhere"
  ln -s "$home/elsewhere" "$home/.teztap"
  run_hook "$home" "$KEY_A"
  if expect_quiet "~/.teztap — ссылка: тихо"; then
    if [ -z "$(ls -A "$home/elsewhere")" ] && [ "$(mode "$home/elsewhere")" = 755 ]; then
      ok "~/.teztap — ссылка: ничего не записано, права цели прежние"
    else
      fail "~/.teztap — ссылка: запись через ссылку" "$(ls -lA "$home/elsewhere"; mode "$home/elsewhere")"
    fi
  fi

  # 13. Файл ключа — ссылка на папку: ничего не пишем в папку по ссылке.
  home=$(new_home "")
  mkdir -m 700 "$home/.teztap"
  mkdir "$home/elsewhere"
  ln -s "$home/elsewhere" "$home/.teztap/question-search.header"
  run_hook "$home" "$KEY_A"
  if expect_quiet "файл ключа — ссылка на папку: тихо"; then
    if [ -z "$(ls -A "$home/elsewhere")" ] && [ -L "$home/.teztap/question-search.header" ] &&
      [ "$(ls -A "$home/.teztap")" = question-search.header ]; then
      ok "файл ключа — ссылка на папку: ничего не записано"
    else
      fail "файл ключа — ссылка на папку: что-то записано" "$(ls -lA "$home/elsewhere" "$home/.teztap")"
    fi
  fi

  # 14–15. Сбой переименования и сигнал во время записи: файл ключа прежний, временного не
  # осталось. `mv` подменяется своим в начале PATH: падает или шлёт хуку TERM.
  mkdir -p "$WORK/mv-fails" "$WORK/mv-signals"
  printf '#!/bin/sh\nexit 1\n' >"$WORK/mv-fails/mv"
  printf '#!/bin/sh\nkill -TERM "$PPID"\nexit 1\n' >"$WORK/mv-signals/mv"
  chmod 755 "$WORK/mv-fails/mv" "$WORK/mv-signals/mv"
  for case_name in mv-fails mv-signals; do
    home=$(home_with_key "")
    before=$(snapshot "$home/.teztap/question-search.header")
    (umask 022; env -i PATH="$WORK/$case_name:$PATH" HOME="$home" CLAUDE_PLUGIN_OPTION_API_KEY="$KEY_B" \
      "$HOOK_SHELL" "$HOOK" >"$WORK/out" 2>"$WORK/err")
    RC=$?
    expect_quiet "$case_name — тихо" &&
      expect_unchanged "$case_name — файл прежний, временного файла нет" "$home" "$before"
  done

  # 16. Унаследованная трассировка (`sh -x`, SHELLOPTS=xtrace у bash) не печатает ключ.
  for case_name in "sh -x" "SHELLOPTS=xtrace"; do
    home=$(new_home "")
    if [ "$case_name" = "sh -x" ]; then
      (umask 022; env -i PATH="$PATH" HOME="$home" CLAUDE_PLUGIN_OPTION_API_KEY="$KEY_A" \
        "$HOOK_SHELL" -x "$HOOK" >"$WORK/out" 2>"$WORK/err")
    else
      (umask 022; env -i PATH="$PATH" HOME="$home" CLAUDE_PLUGIN_OPTION_API_KEY="$KEY_A" SHELLOPTS=xtrace \
        "$HOOK_SHELL" "$HOOK" >"$WORK/out" 2>"$WORK/err")
    fi
    RC=$?
    if [ "$RC" -ne 0 ]; then fail "$case_name — код выхода $RC"
    elif [ -s "$WORK/out" ]; then fail "$case_name — хук печатает в stdout"
    elif grep -q -- "$KEY_A" "$WORK/err"; then fail "$case_name — ключ в трассировке"
    else expect_key_file "$case_name — ключа в выводе нет, файл записан" "$home" "$KEY_A"
    fi
  done
fi

# --- JSON ---------------------------------------------------------------------------------

# Разбор JSON — jq, а без него python3 (JSON_TOOL=python3 — проверить этот путь при наличии jq).
# Нет ни того, ни другого — это провал проверки, а не пропуск.
JSON_TOOL=${JSON_TOOL:-}
if [ -z "$JSON_TOOL" ]; then
  if command -v jq >/dev/null 2>&1; then JSON_TOOL=jq
  elif command -v python3 >/dev/null 2>&1; then JSON_TOOL=python3
  else JSON_TOOL=none
  fi
fi

json_valid() {
  case $JSON_TOOL in
    jq) jq empty "$1" >/dev/null 2>&1 ;;
    python3) python3 -I -m json.tool "$1" >/dev/null 2>&1 ;;
    *) return 1 ;;
  esac
}

# json_get FILE JQ PY — значение поля; в выражении PY разобранный файл называется `d`.
json_get() {
  case $JSON_TOOL in
    jq) jq -r "$2" "$1" 2>/dev/null ;;
    python3)
      python3 -I -c 'import json, sys
d = json.load(open(sys.argv[1], encoding="utf-8"))
v = eval(sys.argv[2])
print(str(v).lower() if isinstance(v, bool) else v)' "$1" "$3" 2>/dev/null ;;
  esac
}

check_value() {
  local name=$1 file=$2 jq_expr=$3 py_expr=$4 want=$5 got
  got=$(json_get "$file" "$jq_expr" "$py_expr")
  if [ "$got" = "$want" ]; then ok "$name"; else fail "$name" "получено: $got"; fi
}

PLUGIN_JSON="$PLUGIN_ROOT/.claude-plugin/plugin.json"
HOOKS_JSON="$PLUGIN_ROOT/hooks/hooks.json"
MARKET_JSON="$REPO_ROOT/.claude-plugin/marketplace.json"
OWN='[p for p in d["plugins"] if p["name"] == "teztap-question-search"][0]'

if [ "$JSON_TOOL" = none ]; then
  fail "JSON: нет ни jq, ни python3 — файлы и значения не проверены"
else
  for file in "$PLUGIN_JSON" "$HOOKS_JSON" "$MARKET_JSON"; do
    if [ ! -f "$file" ]; then fail "JSON: нет файла ${file#"$REPO_ROOT"/}"; continue; fi
    if json_valid "$file"; then ok "JSON ($JSON_TOOL): ${file#"$REPO_ROOT"/}"; else fail "JSON: ${file#"$REPO_ROOT"/}"; fi
  done

  check_value "plugin.json: name" "$PLUGIN_JSON" '.name' 'd["name"]' "teztap-question-search"
  check_value "plugin.json: displayName" "$PLUGIN_JSON" '.displayName' 'd["displayName"]' "TEZTAP: поиск вопросов"
  check_value "plugin.json: version" "$PLUGIN_JSON" '.version' 'd["version"]' "0.2.0"
  check_value "plugin.json: description не пустое" "$PLUGIN_JSON" \
    '.description | length > 0' 'len(d["description"]) > 0' "true"
  check_value "plugin.json: в userConfig только api_key" "$PLUGIN_JSON" \
    '.userConfig | keys | join(",")' '",".join(sorted(d["userConfig"]))' "api_key"
  check_value "plugin.json: api_key.type" "$PLUGIN_JSON" \
    '.userConfig.api_key.type' 'd["userConfig"]["api_key"]["type"]' "string"
  check_value "plugin.json: api_key.title" "$PLUGIN_JSON" \
    '.userConfig.api_key.title' 'd["userConfig"]["api_key"]["title"]' "Ключ редактора TEZTAP"
  check_value "plugin.json: api_key.description не пустое" "$PLUGIN_JSON" \
    '.userConfig.api_key.description | length > 0' 'len(d["userConfig"]["api_key"]["description"]) > 0' "true"
  check_value "plugin.json: api_key.required" "$PLUGIN_JSON" \
    '.userConfig.api_key.required' 'd["userConfig"]["api_key"]["required"]' "true"
  check_value "plugin.json: api_key.sensitive" "$PLUGIN_JSON" \
    '.userConfig.api_key.sensitive' 'd["userConfig"]["api_key"]["sensitive"]' "true"
  check_value "hooks.json: SessionStart запускает save-key.sh через sh" "$HOOKS_JSON" \
    '.hooks.SessionStart[0].hooks[0].command' 'd["hooks"]["SessionStart"][0]["hooks"][0]["command"]' \
    'sh "${CLAUDE_PLUGIN_ROOT}/hooks/save-key.sh"'
  check_value "marketplace.json: source второго плагина" "$MARKET_JSON" \
    '.plugins[] | select(.name == "teztap-question-search") | .source' "$OWN[\"source\"]" "./plugins/question-search"
  check_value "marketplace.json: displayName второго плагина" "$MARKET_JSON" \
    '.plugins[] | select(.name == "teztap-question-search") | .displayName' "$OWN[\"displayName\"]" \
    "TEZTAP: поиск вопросов"
  check_value "marketplace.json: первый плагин на месте" "$MARKET_JSON" \
    '.plugins[0] | "\(.name) \(.source)"' '"%s %s" % (d["plugins"][0]["name"], d["plugins"][0]["source"])' \
    "teztap-package-check ./"
fi

# --- скилл --------------------------------------------------------------------------------

SKILL_MD="$PLUGIN_ROOT/skills/find-questions/SKILL.md"
EXPR_MD="$PLUGIN_ROOT/skills/find-questions/expressions.md"

if [ ! -f "$SKILL_MD" ] || [ ! -f "$EXPR_MD" ]; then
  fail "скилл: нет SKILL.md или expressions.md"
else
  # Каждая команда curl — в одном безопасном виде: ключ только из файла, без опций, которые печатают
  # заголовки, адрес — только действие веба (`app/api/editor/[action]`). Командой считается любое `curl`,
  # за которым идёт не русское слово, тире или знак препинания (то есть опция, кавычка, `$`, `@`, адрес,
  # латиница, цифра, АДРЕС или ВРЕМ), — и в начале строки, и посреди фразы; она должна занимать строку
  # целиком, от `curl` до адреса. Русская речь вокруг слова curl («передать его curl как…») — не команда.
  CURL_PREFIX='curl -q -sS --max-redirs 0 -H @"$HOME/.teztap/question-search.header" -H '\''Content-Type: application/json'\'' '
  CURL_REST='^-d @"ВРЕМ/[a-z0-9]+\.json" -o "ВРЕМ/[a-z0-9]+\.(json|xlsx)" -w '\''[^'\'']*'\'' "АДРЕС/api/editor/(search|export|packages|topics|scan)"$'
  actions=" "
  curl_lines=0
  curl_bad=0
  while IFS= read -r line; do
    curl_lines=$((curl_lines + 1))
    cmd_line=${line#"${line%%[![:space:]]*}"}
    rest=${cmd_line#"$CURL_PREFIX"}
    if [ "$rest" != "$cmd_line" ] && [[ $rest =~ $CURL_REST ]]; then
      actions="$actions${BASH_REMATCH[2]} "
    else
      curl_bad=$((curl_bad + 1))
      fail "скилл: команда curl не в безопасном виде" "$line"
    fi
  done < <(grep -hE "curl([[:space:]]+([-\"'\$@/\\{A-Za-z0-9]|АДРЕС|ВРЕМ)|[-\"'\$@/=])" "$SKILL_MD" "$EXPR_MD")
  if [ "$curl_lines" -eq 0 ]; then fail "скилл: команд curl не найдено"
  elif [ "$curl_bad" -eq 0 ]; then ok "скилл: команды curl ($curl_lines) — ключ из файла, без лишних опций"
  fi
  for action in search export packages topics scan; do
    case $actions in
      *" $action "*) ok "скилл: есть команда $action" ;;
      *) fail "скилл: нет команды curl для $action" ;;
    esac
  done

  for name in topics scan tours categories devices packages; do
    if grep -qF "\`$name\`" "$SKILL_MD"; then ok "скилл называет \`$name\`"; else fail "скилл не называет \`$name\`"; fi
  done

  # Категории и приёмы скилл берёт из словаря (`topics`), своего списка у него нет: из каждого списка в
  # тексте скилла — не больше двух значений, как примеры. Значение считается названным, если оно в кавычках
  # ("…", «…», `…`) или, если в нём несколько слов, встречается где угодно; одно слово без кавычек — обычная
  # речь («порядок», «перевод»). Размер словарей закреплён (как в ядре: 35 категорий, 14 приёмов): файл не
  # обрежется и не опустеет незаметно; изменился словарь в ядре — обнови файл и число здесь.
  dictionary_check() { # $1 — файл словаря, $2 — что в нём, $3 — сколько значений должно быть
    local value found="" total=0 named=0
    while IFS= read -r value; do
      total=$((total + 1))
      if grep -qF -e "\"${value}\"" -e "«${value}»" -e "\`${value}\`" "$SKILL_MD" "$EXPR_MD" ||
        { case $value in *" "*) true ;; *) false ;; esac && grep -qF -e "$value" "$SKILL_MD" "$EXPR_MD"; }; then
        named=$((named + 1))
        found="$found «${value}»"
      fi
    done < <(grep -v -e '^#' -e '^$' "$1")
    if [ "$total" -ne "$3" ]; then
      fail "словарь тестов: значений $total, а должно быть $3" "$1"
    else
      ok "словарь тестов: $total $2"
    fi
    if [ "$named" -le 2 ]; then
      ok "скилл: своего списка нет — $2 из словаря названо $named из $total"
    else
      fail "скилл: в тексте $named из $total ($2) — похоже на вставленный список" "$found"
    fi
  }
  dictionary_check "$PLUGIN_ROOT/tests/categories.txt" "категорий" 35
  dictionary_check "$PLUGIN_ROOT/tests/devices.txt" "приёмов" 14

  # Словарь тестов совпадает с ядром (если ядро рядом): CATEGORIES и DEVICES из passport_schema.py.
  if [ -n "${TEZTAP_CORE_DIR-}" ]; then
    schema="$TEZTAP_CORE_DIR/src/teztap_core/services/editor/passport_schema.py"
    for pair in "CATEGORIES categories" "DEVICES devices"; do
      set -- $pair
      core_values=$(sed -n "/^$1 = (/,/^)/p" "$schema" 2>/dev/null | sed -n 's/^    "\(.*\)",$/\1/p')
      if [ -n "$core_values" ] && [ "$core_values" = "$(grep -v -e '^#' -e '^$' "$PLUGIN_ROOT/tests/$2.txt")" ]; then
        ok "словарь тестов $2.txt совпадает с ядром"
      else
        fail "словарь тестов $2.txt не совпадает с $1 ядра" "$schema"
      fi
    done
  fi
fi

printf '\n%d ok, %d failed\n' "$PASSED" "$FAILED"
[ "$FAILED" -eq 0 ]
