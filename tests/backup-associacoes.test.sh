#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
repo=$(cd "$(dirname "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
mkdir -p "$tmp/bin" "$tmp/out"
printf '#!/usr/bin/env bash\necho 0\n' > "$tmp/bin/id"
cat > "$tmp/bin/gpg" <<'MOCK'
#!/usr/bin/env bash
if [[ $* == *--list-keys* ]]; then
 [[ ${FAIL_KEY:-0} == 0 ]] || exit 1
 printf 'pub:u:4096:1:abc:1::::::sc:\nfpr:::::::::D68A2BC319C27B359BA0ACD409B2CD3733A8D512:\nsub:u:4096:1:def:1::::::e:\n'
else
 [[ ${FAIL_CRYPT:-0} == 0 ]] || exit 1
 cat
fi
MOCK
cat > "$tmp/bin/tar" <<'MOCK'
#!/usr/bin/env bash
printf 'conteudo simulado'
[[ ${FAIL_SOURCE:-0} == 0 ]]
MOCK
chmod 700 "$tmp/bin/"*
cp "$repo/scripts/backup-associacoes-common.sh" "$repo/scripts/backup-config-associacoes.sh" "$repo/scripts/backup-caminhos-seguros.py" "$tmp/"
OUT_TEST="$tmp/out" SCRIPT_TEST="$tmp/backup-caminhos-seguros.py" REPO_TEST="$repo" python3 - <<'PYCODE'
import os, pathlib
p=pathlib.Path(os.environ['SCRIPT_TEST'])
s=p.read_text().replace("root = abrir_diretorio_seguro('/var/backups/nexora-associacoes', modo_final=0o700)", "root = os.open(" + repr(os.environ['OUT_TEST']) + ", os.O_RDONLY | os.O_DIRECTORY)")
p.write_text(s)
base=p.parent
import importlib.util
repo=pathlib.Path(os.environ['REPO_TEST'])
spec=importlib.util.spec_from_file_location('fixture_origens',repo/'tests/backup-origens-seguras.test.py')
fixture=importlib.util.module_from_spec(spec);spec.loader.exec_module(fixture)
fixture.preparar_fixture(repo,base,base,base/'secrets')
for name in ('backup-config-associacoes.sh','backup-associacoes-common.sh'):
 f=base/name
 s=f.read_text().replace('/root/nexora-backup-revisado',str(base))
 s=s.replace('/usr/bin/python3 -I "$ADMIN_DIR/backup-admin-associacoes.py" --verificar','/usr/bin/true')
 for cmd in ('id','tar','gpg'):
  s=s.replace('/usr/bin/'+cmd,str(base/'bin'/cmd))
 f.write_text(s)
PYCODE
export PATH="$tmp/bin:$PATH"
export NEXORA_ADMIN_AUTORIZADO=1
fpr=D68A2BC319C27B359BA0ACD409B2CD3733A8D512
run() { printf '%s\n' "$1" | bash "$tmp/backup-config-associacoes.sh" --confirmar-backup >"$tmp/log" 2>&1; }
if run BAD; then echo 'Fingerprint incorreto aceito'; exit 1; fi
if FAIL_KEY=1 run "$fpr"; then echo 'Chave ausente aceita'; exit 1; fi
if FAIL_CRYPT=1 run "$fpr"; then echo 'Falha de cifra aceita'; exit 1; fi
if FAIL_SOURCE=1 run "$fpr"; then echo 'Falha de origem aceita'; exit 1; fi
[[ -z $(find "$tmp/out" -mindepth 1 -print -quit) ]] || { echo 'Parcial não removido'; exit 1; }
if run "$fpr"; then
  :
else
  status=$?
  printf 'Falha no processo fictício (código %s):\n' "$status" >&2
  cat "$tmp/log" >&2
  exit "$status"
fi
dir=$(find "$tmp/out" -mindepth 1 -maxdepth 1 -type d)
(cd "$dir" && sha256sum -c SHA256SUMS >/dev/null)
[[ $(stat -c %a "$dir") == 700 && $(stat -c %a "$dir/configuracoes.tar.gpg") == 600 && $(stat -c %a "$dir/MANIFESTO.txt") == 600 && $(stat -c %a "$dir/SHA256SUMS") == 600 ]]
rg -q '^estado_validacao=AGUARDANDO_VALIDACAO_EXTERNA$' "$dir/MANIFESTO.txt"
! rg -q 'conteudo simulado' "$tmp/log"
printf 'corrupcao' >> "$dir/configuracoes.tar.gpg"
if (cd "$dir" && sha256sum -c SHA256SUMS >/dev/null 2>&1); then echo 'Checksum corrompido aceito'; exit 1; fi
! rg -q -- '--decrypt|list-secret-keys' "$repo/scripts/backup-config-associacoes.sh" "$repo/scripts/backup-mongo-associacoes.sh" "$repo/scripts/backup-associacoes-common.sh"
rg -q '127\.0\.0\.1:27018/nexora_associacoes' "$repo/scripts/backup-origens-seguras.py"
! rg -q 'mongodb://[^[:space:]]*27017' "$repo/scripts/backup-mongo-associacoes.sh"
echo 'Simulações de backup: OK'
