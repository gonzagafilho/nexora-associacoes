#!/bin/bash
set -Eeuo pipefail
umask 077
readonly ADMIN_DIR=/root/nexora-backup-revisado
[[ ${NEXORA_ADMIN_AUTORIZADO:-} == 1 ]] || { printf '%s\n' 'Use o ponto de entrada administrativo.' >&2; exit 1; }
[[ $(/usr/bin/readlink -f -- "$0") == "$ADMIN_DIR/backup-config-associacoes.sh" && ! -L $0 ]] || { printf '%s\n' 'Execução fora do diretório administrativo recusada.' >&2; exit 1; }
/usr/bin/python3 -I "$ADMIN_DIR/backup-admin-associacoes.py" --verificar
source "$ADMIN_DIR/backup-associacoes-common.sh"
if [[ ${1:-} == --gerar-fluxo && ${2:-} == --confirmar-backup && $# -eq 2 ]]; then
  /usr/bin/python3 -I "$ADMIN_DIR/backup-origens-seguras.py" tar |
    /usr/bin/gpg --batch --trust-model always --recipient "$FINGERPRINT_AUTORIZADO" --encrypt
  exit
fi
[[ $(/usr/bin/id -u) -eq 0 && ${1:-} == '--confirmar-backup' && $# -eq 1 ]] || { echo 'Requer root e --confirmar-backup.' >&2; exit 1; }
read -r -p 'Fingerprint completo da chave de recuperação: ' recipient
validar_destinatario "$recipient"
/usr/bin/python3 -I "$ADMIN_DIR/backup-caminhos-seguros.py" config -- /bin/bash "$0" --gerar-fluxo --confirmar-backup
