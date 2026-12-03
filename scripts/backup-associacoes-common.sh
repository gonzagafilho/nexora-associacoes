#!/bin/bash
# Biblioteca interna dos backups; não recebe caminhos de destino externos.
set -Eeuo pipefail
umask 077
readonly FINGERPRINT_AUTORIZADO=D68A2BC319C27B359BA0ACD409B2CD3733A8D512
validar_destinatario() {
  local informado=$1 chaves
  [[ ${informado^^} == "$FINGERPRINT_AUTORIZADO" ]] || { echo 'Fingerprint não autorizado.' >&2; return 1; }
  chaves=$(/usr/bin/gpg --batch --with-colons --fixed-list-mode --list-keys "$FINGERPRINT_AUTORIZADO" 2>/dev/null) || { echo 'Chave pública indisponível.' >&2; return 1; }
  printf '%s\n' "$chaves" | /usr/bin/python3 -I -c '
import sys,time
rows=[line.rstrip("\n").split(":") for line in sys.stdin]
now=int(time.time()); primary=False; found=False; valid_primary=False
for i,r in enumerate(rows):
 if r[0]=="pub":
  primary=(i+1<len(rows) and rows[i+1][0]=="fpr" and rows[i+1][9]=="D68A2BC319C27B359BA0ACD409B2CD3733A8D512")
  valid_primary=primary and r[1] not in ("r","e","d","i") and (not r[6] or int(r[6])>now)
 elif r[0]=="sub" and primary and valid_primary:
  if r[1] not in ("r","e","d","i") and "e" in r[11] and (not r[6] or int(r[6])>now): found=True
if not found: sys.exit("Chave ou subchave pública de criptografia inválida, expirada ou indisponível.")
'
}
