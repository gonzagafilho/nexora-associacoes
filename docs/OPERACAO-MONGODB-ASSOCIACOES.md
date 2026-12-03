# Preparação operacional — MongoDB exclusivo

Estado informado pelo administrador: instância exclusiva em 127.0.0.1:27018, banco nexora_associacoes. A instância anterior em 27017 e o banco dcnet permanecem fora de escopo. O estado dos serviços e credenciais não foi verificado pelo sandbox.

## Bloqueios de partida

O backend exige URI autenticada para 127.0.0.1:27018/nexora_associacoes, rejeita outras opções de URI exceto authSource=nexora_associacoes e usa directConnection, autoIndex=false e autoCreate=false. Nenhum índice é criado automaticamente: antes de produção inventariar e aprovar separadamente criação dos índices necessários, conflitos e testes. A ausência de índices pode prejudicar integridade e desempenho.

As capacidades de renovação, alertas, workflows, pagamentos externos, webhooks, push e cadastro público exigem flags explícitas. Não as habilite sem revisar toda a cadeia, permissões e impactos. As rotas SaaS /api/subscription/admin estão bloqueadas porque aceitam papéis locais como administradores globais. A criação de notificações por outras operações e outras chamadas externas, como obtenção de imagens para PDFs, ainda requerem revisão; as flags não constituem firewall geral. A aplicação não foi ligada.

## Ambiente: procedimento futuro, não executado

Antes de mudar .env, obter fingerprint da chave pública de backup, verificar com o responsável por canal independente e testar que a chave privada correspondente consegue descriptografar. Preservar em cópia cifrada fora do servidor tanto o .env antigo quanto os três arquivos /root/.secrets/nexora-associacoes/*.json. Não sobrescrever um backup anterior; conferir SHA-256 e uma descriptografia completa. Sem chave de recuperação validada, parar.

O comando abaixo deve ser executado pelo administrador após autorização de alteração do .env. Solicita o fingerprint sem exibir segredos. Exige GPG configurado para root com chave pública e privada recuperáveis; usa diretório exclusivo com permissões restritas. A cópia cifrada local não substitui cópia externa.

```bash
sudo bash <<'SH'
set -euo pipefail
umask 077
read -r -p 'Fingerprint completo da chave GPG de recuperação: ' recipient
[[ "$recipient" =~ ^[A-Fa-f0-9]{40,64}$ ]] || { echo 'Fingerprint inválido'; exit 1; }
root=/home/servidor-dcnet/backups/nexora-associacoes
backup=$(mktemp -d "$root/credenciais-$(date -u +%Y%m%dT%H%M%SZ)-XXXXXXXX")
tar -C / --transform='s#^#preservado/#' -cf - \
  home/servidor-dcnet/apps/associacao-bolepix/backend/.env \
  root/.secrets/nexora-associacoes/admin.json \
  root/.secrets/nexora-associacoes/app.json \
  root/.secrets/nexora-associacoes/backup.json |
  gpg --batch --yes --trust-model always --recipient "$recipient" --encrypt -o "$backup/configuracoes.tar.gpg"
gpg --batch --decrypt "$backup/configuracoes.tar.gpg" >/dev/null
(cd "$backup" && sha256sum configuracoes.tar.gpg > SHA256SUMS && sha256sum -c SHA256SUMS)
BACKUP_DIR="$backup" python3 - <<'PY'
import json, os, pathlib, re, tempfile, urllib.parse
p=pathlib.Path('/home/servidor-dcnet/apps/associacao-bolepix/backend/.env')
s=json.loads(pathlib.Path('/root/.secrets/nexora-associacoes/app.json').read_text())
if s.get('username') != 'nexora_associacoes_app' or not s.get('password'): raise SystemExit('Credencial de aplicação inválida')
uri='mongodb://'+urllib.parse.quote(s['username'],safe='')+':'+urllib.parse.quote(s['password'],safe='')+'@127.0.0.1:27018/nexora_associacoes?authSource=nexora_associacoes'
keys=['MONGO_URI','NEXORA_RENEWAL_JOB_ENABLED','NEXORA_ALERT_JOB_ENABLED','NEXORA_ALERTS_ENABLED','NEXORA_WORKFLOWS_ENABLED','NEXORA_PAYMENTS_ENABLED','NEXORA_WEBHOOKS_ENABLED','NEXORA_PUSH_ENABLED','NEXORA_PUBLIC_SIGNUP_ENABLED']
old=p.read_text(); lines=[line for line in old.splitlines() if not re.match(r'^\s*(?:export\s+)?('+ '|'.join(keys) +r')\s*=',line)]
lines.append('MONGO_URI='+uri)
lines.extend(k+'=false' for k in keys[1:])
fd,tmp=tempfile.mkstemp(prefix='.env.nexora-',dir=p.parent)
try:
 os.fchmod(fd,0o600)
 os.fchown(fd,p.stat().st_uid,p.stat().st_gid)
 with os.fdopen(fd,'w') as f: f.write('\n'.join(lines)+'\n'); f.flush(); os.fsync(f.fileno())
 os.replace(tmp,p)
except BaseException:
 try: os.unlink(tmp)
 except OSError: pass
 raise
print('Configuração preparada; credenciais não exibidas.')
PY
echo "Backup cifrado: $backup"
SH
```

Antes de iniciar, verificar privadamente JWT_SECRET forte (mínimo 32 caracteres) e chave de criptografia de credenciais; preservar chaves já usadas para dados criptografados. Este comando não altera essas chaves nem inicia o processo.

## Primeiro administrador

`owner` é papel de uma associação, não é administrador global. Foi preparado modelo separado, autenticação com escopo próprio e provisionamento interativo de singleton. O acesso de plataforma permanece desativado por padrão (`NEXORA_PLATFORM_LOGIN_ENABLED=false`). Não executar `npm run seed`: o seed legado tem senha de demonstração e foi bloqueado. Antes de provisionar, revisar a implementação, o backup, os índices, a recuperação, a auditoria e a autorização das rotas; os testes usam mocks e não comprovam concorrência ou integração real. O script `NEXORA_PROVISION_CONFIRM=FIRST_PLATFORM_ADMIN node src/scripts/provision-platform-admin.js` faz escrita real e somente poderá ser executado após autorização específica, em terminal interativo. Não habilitar signup público para contornar a ausência de administrador.

O inventário de modelos agora inclui PlatformAdmin. A inicialização explícita de índices `NEXORA_INDEX_APPLY_CONFIRM=nexora_associacoes:27018 node src/scripts/prepare-indexes.js --apply` altera o banco e ainda não está autorizada. O modo sem `--apply` apenas lista os índices declarados. Nenhum desses comandos foi executado com escrita.

## Backup MongoDB independente — desenho para implementação posterior

Usar identidade nexora_associacoes_backup em 27018, arquivo de configuração de mongodump 0600 fora do Git, saída em fluxo diretamente cifrada para destinatário GPG validado, diretório com um backup por timestamp, SHA-256 do arquivo cifrado, cópia fora do servidor e monitoramento. Exemplo de política a aprovar: diários 30 dias, semanais 12 semanas, mensais 12 meses; não aplicar exclusão automática até aprovar retenção e verificar cópia externa. Como a instância é standalone, coordenar interrupção das escritas para obter um ponto consistente; um dump sob escrita não garante consistência de ponto no tempo. Testar restauração somente em destino explicitamente autorizado, sem sobrescrever o banco antigo, e verificar coleções, índices, vínculos e arquivos. A senha da conta de backup não deve aparecer em argumentos, logs ou URI impressa. Nenhum dump, backup cifrado ou teste de restauração foi executado nesta etapa.

## Rollback

Antes de qualquer conexão, preservar as alterações em commit revisado ou cópia de segurança. Para reverter o código, restaurar apenas arquivos alterados desta etapa a partir de uma revisão aprovada, sem descartar alterações de terceiros. Caso o .env tenha sido mudado após autorização, restaurar a cópia cifrada para arquivo temporário protegido, conferir proprietário e modo e substituir atomicamente; não reiniciar a API. A URI antiga não deverá ser reutilizada: a identidade foi aposentada e o banco é compartilhado. Não alterar a instância MongoDB original.
