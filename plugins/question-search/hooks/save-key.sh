#!/bin/sh
set +x
# Хук SessionStart плагина «TEZTAP: поиск вопросов» (macOS и Linux).
#
# Кладёт ключ редактора из настройки плагина (Claude Code передаёт её хукам переменной
# CLAUDE_PLUGIN_OPTION_API_KEY) в ~/.teztap/question-search.header одной строкой
# «Authorization: Bearer <ключ>» — для `curl -H @файл` в скилле, чтобы ключ не попадал в команды.
# Authorization, а не свой заголовок: его обратный прокси по умолчанию не пишет в журнал.
#
# - `set +x` первой строкой: унаследованная трассировка (`sh -x`, SHELLOPTS) не напечатает ключ.
# - Пробелы и переводы строк по краям значения — след копирования: обрезаются. Остальное должно
#   быть токеном ^[A-Za-z0-9_-]{20,}$, иначе (и если переменной нет) файл не трогается.
# - ~/.teztap — ссылка или на месте файла ключа папка: ничего не пишем (запись ушла бы не туда).
# - Папка 700, файл 600; запись во временный файл рядом и переименование — файл всегда целый;
#   временный файл удаляется при любом выходе, в том числе по сигналу.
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
file=$dir/question-search.header
[ -L "$dir" ] && exit 0
mkdir -p "$dir" || exit 0
[ -L "$dir" ] && exit 0
[ -d "$file" ] && exit 0
chmod 700 "$dir" || exit 0

tmp=
trap 'if [ -n "$tmp" ]; then rm -f "$tmp"; fi' EXIT
trap 'exit 0' HUP INT TERM
tmp=$(mktemp "$dir/question-search.header.XXXXXX") || exit 0
if printf 'Authorization: Bearer %s\n' "$key" >"$tmp" && chmod 600 "$tmp" && mv -f "$tmp" "$file"; then
  tmp=
fi
exit 0
