#!/bin/bash
set -Eeuo pipefail
umask 077
readonly ADMIN_DIR=/root/nexora-backup-revisado
[[ ${NEXORA_ADMIN_AUTORIZADO:-} == 1 ]] || { printf '%s\n' 'Use o ponto de entrada administrativo.' >&2; exit 1; }
[[ $(/usr/bin/readlink -f -- "$0") == "$ADMIN_DIR/backup-mongo-associacoes.sh" && ! -L $0 ]] || { printf '%s\n' 'Execução fora do diretório administrativo recusada.' >&2; exit 1; }
/usr/bin/python3 -I "$ADMIN_DIR/backup-admin-associacoes.py" --verificar
source "$ADMIN_DIR/backup-associacoes-common.sh"
if [[ ${1:-} == --gerar-fluxo && ${2:-} == --writes-paused && $# -eq 3 ]]; then
  /usr/bin/python3 -I "$ADMIN_DIR/backup-origens-seguras.py" validar-config "$3"
  /usr/bin/mongodump --config "$3" --db nexora_associacoes --archive --gzip --quiet |
    /usr/bin/gpg --batch --trust-model always --recipient "$FINGERPRINT_AUTORIZADO" --encrypt
  exit
fi
[[ $(/usr/bin/id -u) -eq 0 ]] || { echo 'Execute como root.' >&2; exit 1; }
[[ ${1:-} == '--writes-paused' && $# -eq 1 ]] || { echo 'Confirme a pausa contínua de escritas com --writes-paused.' >&2; exit 1; }
read -r -p 'Fingerprint completo da chave de recuperação: ' recipient
validar_destinatario "$recipient"
config=
trap '[[ -z $config ]] || /usr/bin/rm -f -- "$config"' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
/usr/bin/python3 -I "$ADMIN_DIR/backup-origens-seguras.py" validar-diretorio
config=$(/usr/bin/mktemp /root/.secrets/nexora-associacoes/.dump-config-XXXXXXXX)
/usr/bin/chmod 600 "$config"
/usr/bin/python3 -I "$ADMIN_DIR/backup-origens-seguras.py" mongo-config "$config"
/usr/bin/python3 -I "$ADMIN_DIR/backup-caminhos-seguros.py" mongo -- /bin/bash "$0" --gerar-fluxo --writes-paused "$config"
