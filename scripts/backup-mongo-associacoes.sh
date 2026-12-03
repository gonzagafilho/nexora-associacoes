#!/usr/bin/env bash
set -Eeuo pipefail
umask 077

# Run only after stopping writes to the standalone database and verifying the
# recipient fingerprint and recoverability. Never changes MongoDB data.
[[ $(id -u) -eq 0 ]] || { echo 'Execute como root.' >&2; exit 1; }
[[ ${1:-} == '--writes-paused' && $# -eq 1 ]] || { echo 'Confirme a pausa de escritas com --writes-paused.' >&2; exit 1; }
read -r -p 'Fingerprint completo da chave GPG de recuperação: ' recipient
[[ $recipient =~ ^[A-Fa-f0-9]{40,64}$ ]] || { echo 'Fingerprint inválido.' >&2; exit 1; }
root=/home/servidor-dcnet/backups/nexora-associacoes
mkdir -p "$root"
chmod 700 "$root"
work=$(mktemp -d "$root/mongo-$(date -u +%Y%m%dT%H%M%SZ)-XXXXXXXX")
config=$(mktemp /root/.secrets/nexora-associacoes/.dump-config-XXXXXXXX)
trap 'rm -f -- "$config"' EXIT
CONFIG_PATH="$config" python3 - <<'PY'
import json, os, pathlib, urllib.parse
v=json.loads(pathlib.Path('/root/.secrets/nexora-associacoes/backup.json').read_text())
if v.get('username')!='nexora_associacoes_backup' or not v.get('password'): raise SystemExit('Credencial de backup inválida')
uri='mongodb://'+urllib.parse.quote(v['username'],safe='')+'@127.0.0.1:27018/nexora_associacoes?authSource=nexora_associacoes&directConnection=true'
with open(os.environ['CONFIG_PATH'],'w') as f:
 f.write('uri: '+json.dumps(uri)+'\npassword: '+json.dumps(v['password'])+'\n')
PY
mongodump --config "$config" --db nexora_associacoes --archive --gzip --quiet |
  gpg --batch --trust-model always --recipient "$recipient" --encrypt -o "$work/nexora-associacoes.archive.gz.gpg"
gpg --batch --decrypt "$work/nexora-associacoes.archive.gz.gpg" >/dev/null
(cd "$work" && sha256sum nexora-associacoes.archive.gz.gpg > SHA256SUMS && sha256sum -c SHA256SUMS)
printf 'Arquivo cifrado: %s\n' "$work/nexora-associacoes.archive.gz.gpg"
echo 'Transfira uma cópia protegida para fora do servidor e teste a restauração em destino autorizado.'
