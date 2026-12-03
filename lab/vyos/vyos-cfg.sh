#!/bin/vbash
# Uruchamia polecenia konfiguracyjne VyOS z pliku (jedno na linię) w jednej sesji `configure`.
# Użycie (w kontenerze vyos, jako użytkownik vyos):  vbash /lab-vyos/vyos-cfg.sh /lab-vyos/conf/base.conf
CFG_FILE="$1"   # zapamiętane przed script-template, który nadpisuje argumenty
source /opt/vyatta/etc/functions/script-template
configure
while IFS= read -r line || [ -n "$line" ]; do
    case "$line" in ''|'#'*) continue ;; esac
    # "delete" czegoś, czego nie ma, nie jest błędem (reset przed każdym scenariuszem)
    eval "$line" || case "$line" in delete*) ;; *) echo "BLAD: $line" >&2; exit 1 ;; esac
done < "$CFG_FILE"
commit || exit 1
exit
