#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
[[ $(id -u) -eq 0 && ${1:-} == '--confirmar-backup' && $# -eq 1 ]] || { echo 'Requer root e --confirmar-backup.' >&2; exit 1; }
read -r -p 'Fingerprint completo da chave de recuperação: ' recipient
[[ $recipient =~ ^[A-Fa-f0-9]{40,64}$ ]] || { echo 'Fingerprint inválido.' >&2; exit 1; }
gpg --batch --list-keys "$recipient" >/dev/null
gpg --batch --list-secret-keys "$recipient" >/dev/null
root=/home/servidor-dcnet/backups/nexora-associacoes
mkdir -p "$root"
work=$(mktemp -d "$root/config-$(date -u +%Y%m%dT%H%M%SZ)-XXXXXXXX")
tar -C / -cf - home/servidor-dcnet/apps/associacao-bolepix/backend/.env root/.secrets/nexora-associacoes/admin.json root/.secrets/nexora-associacoes/app.json root/.secrets/nexora-associacoes/backup.json | gpg --batch --trust-model always --recipient "$recipient" --encrypt -o "$work/configuracoes.tar.gpg"
gpg --batch --decrypt "$work/configuracoes.tar.gpg" >/dev/null
(cd "$work" && sha256sum configuracoes.tar.gpg > SHA256SUMS && sha256sum -c SHA256SUMS)
printf 'Backup cifrado: %s\n' "$work"
echo 'Copie para destino externo controlado e confira o checksum fora do servidor.'
