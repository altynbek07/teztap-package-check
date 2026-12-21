#!/bin/sh
# Хук SessionStart плагина «TEZTAP: поиск вопросов» (macOS и Linux).
#
# Кладёт ключ редактора из настройки плагина (Claude Code передаёт её хукам переменной
# CLAUDE_PLUGIN_OPTION_API_KEY) в ~/.teztap/question-search.header одной строкой
# «X-Editor-Key: <ключ>» — для `curl -H @файл` в скилле, чтобы ключ не попадал в команды.
#
# - Пробелы и переводы строк по краям значения — след копирования: обрезаются. Остальное должно
#   быть токеном ^[A-Za-z0-9_-]{20,}$, иначе (и если переменной нет) файл не трогается.
# - Папка 700, файл 600; запись во временный файл рядом и переименование — файл всегда целый.
# - stdout хука SessionStart Claude Code добавляет в контекст Claude: хук не печатает ничего
#   и всегда завершается с кодом 0, чтобы не мешать началу сессии.

umask 077
LC_ALL=C
export LC_ALL

key=${CLAUDE_PLUGIN_OPTION_API_KEY-}
key=${key#"${key%%[![:space:]]*}"}
key=${key%"${key##*[![:space:]]}"}

case $key in
  *[!A-Za-z0-9_-]*) exit 0 ;;
esac
[ "${#key}" -ge 20 ] || exit 0
[ -n "${HOME-}" ] || exit 0

dir=$HOME/.teztap
mkdir -p "$dir" && chmod 700 "$dir" || exit 0
tmp=$(mktemp "$dir/question-search.header.XXXXXX") || exit 0
if printf 'X-Editor-Key: %s\n' "$key" >"$tmp" && chmod 600 "$tmp" &&
  mv -f "$tmp" "$dir/question-search.header"; then
  exit 0
fi
rm -f "$tmp"
exit 0
