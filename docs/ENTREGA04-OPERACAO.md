# Operação da API — fases preparadas, ainda não autorizadas

A API **não está liberada para produção**. Antes de executar operações, verificar o
isolamento de todas as rotas liberadas com testes integrados autorizados, testar
restauração e receber autorização explícita. Não usar o MongoDB 27017. A seleção
da chave privada recuperável e do destino externo cabe ao administrador.

A reserva da porta 3060 no script de recuperação impede partida simultânea na mesma
rede/namespace, mas não garante que outro processo fora desse namespace esteja parado.
Conferir também o processo PM2 antes de recuperar.

## A — Chave, backup cifrado e verificação

Somente leitura:

```bash
command -v gpg; command -v mongodump; command -v mongorestore
sudo gpg --list-secret-keys --keyid-format long
sudo df -h /home/servidor-dcnet/backups/nexora-associacoes
sudo ls -ld /home/servidor-dcnet/backups/nexora-associacoes
```

A relação só mostra metadados, não exporta chave privada. Para nova chave, após
aprovação, executar `sudo gpg --full-generate-key` interativamente, escolher chave de
criptografia com senha forte, anotar o fingerprint e conferi-lo por canal independente.
Guardar a chave privada protegida e recuperável fora do servidor; use um dispositivo
privado montado pelo administrador e `sudo gpg --armor --export-secret-keys FINGERPRINT`
redirecionado diretamente a esse dispositivo, sem imprimir o conteúdo. Importar essa
cópia em ambiente de recuperação autorizado e comprovar que descriptografa arquivo de
teste. A senha da chave e o dispositivo devem ficar sob controle do administrador.
Não continuar sem cópia externa e teste independente.

Após autorização específica e com a chave validada:

```bash
cd /home/servidor-dcnet/apps/associacao-bolepix
sudo ./scripts/backup-config-associacoes.sh --confirmar-backup
sudo ./scripts/backup-mongo-associacoes.sh --writes-paused
```

O segundo comando exige que todas as escritas no banco exclusivo estejam suspensas.
Cada comando pede o fingerprint, cifra em fluxo, valida descriptografia e SHA-256.
Copiar ambas as pastas para o destino externo e executar `sha256sum -c SHA256SUMS`
nesse destino. O administrador define retenção e destino. Descriptografar não prova
restauração: somente um `mongorestore` seguido de verificação de coleções, índices,
contagens e vínculos em destino descartável expressamente autorizado constitui teste
de restauração. Não restaurar sobre 27017 nem sobrescrever produção para testar.

## B — Preparar `.env` (escrita; após autorização e backup validado)

```bash
cd /home/servidor-dcnet/apps/associacao-bolepix
sudo env NEXORA_ENV_CONFIRM=DEDICATED_27018_BACKUP_VERIFIED python3 scripts/configurar-api-associacoes.py
```

O script lê a credencial exclusiva sob root, grava URI para 127.0.0.1:27018,
gerando JWT_SECRET com entropia criptográfica e desabilitando integrações e login
global. Ele invalida JWTs antigos e preserva chaves de criptografia já existentes.
A confirmação é declaração do operador, não verificação automática de cópia externa.

## C — Autenticação MongoDB (somente leitura)

```bash
cd /home/servidor-dcnet/apps/associacao-bolepix/backend
sudo node src/scripts/check-exclusive-mongo.js
```

Faz ping autenticado e verifica a quantidade de grupos de identificadores duplicados,
sem imprimir dados. Se faltar coleção ou permissão, revisar o resultado antes da
criação de índices; este comando não concede permissões nem escreve registros.

## D — Coleções e índices (escrita, somente após autorização)

```bash
cd /home/servidor-dcnet/apps/associacao-bolepix/backend
node src/scripts/prepare-indexes.js
NEXORA_INDEX_APPLY_CONFIRM=nexora_associacoes:27018 node src/scripts/prepare-indexes.js --apply
```

O primeiro comando não conecta; o segundo escreve. Revisar antecipadamente os índices
existentes, duplicatas e privilégios. O índice único de `Tenant.slug` é obrigatório
para evitar cadastros concorrentes duplicados. O script não remove índices existentes.

## E — Primeiro SUPERADMIN (escrita; após autorização)

```bash
cd /home/servidor-dcnet/apps/associacao-bolepix/backend
NEXORA_PROVISION_CONFIRM=FIRST_PLATFORM_ADMIN node src/scripts/provision-platform-admin.js
```

Pede e-mail e senha no terminal sem eco. Não executar seed. A recuperação posterior
requer API parada e `NEXORA_RECOVERY_CONFIRM=OFFLINE_SUPERADMIN_RECOVERY node
src/scripts/recover-platform-admin.js`; a porta deve estar disponível.

## F — Partida inicial restrita (não executar até autorização de partida)

`server.js` vincula a API a 127.0.0.1:3060. **Isso não impede o acesso externo via
Nginx**, que pode atuar como proxy. Antes de iniciar, o administrador deve estabelecer e
comprovar uma restrição externa já autorizada para `/api` e `/health`, ou manter a
API parada. Não modificar Nginx nesta etapa. Validar o mecanismo de rede por teste de
origem externa independente, sem expor credenciais. A lista de rotas no backend não
substitui essa restrição. Após aprovação e isolamento comprovado, iniciar em primeiro
plano, como usuário autorizado:

```bash
cd /home/servidor-dcnet/apps/associacao-bolepix/backend
NEXORA_PLATFORM_LOGIN_ENABLED=true node src/server.js
```

## G — Saúde e autenticação

```bash
curl --fail --silent --show-error http://127.0.0.1:3060/health
```

O acesso global requer login habilitado e criação prévia dos índices. Validar sessão,
perfil e revogação com a identidade real em sessão privada; não colocar senhas ou
JWTs em argumentos de shell, histórico ou logs. A bateria integrada de autenticação e
isolamento ainda precisa ser executada com autorização e dados adequados.

## H — Primeira associação real (escrita; após autorização)

```bash
cd /home/servidor-dcnet/apps/associacao-bolepix/backend
NEXORA_FIRST_REAL_CONFIRM=CREATE_REAL_ASSOCIATION node src/scripts/register-first-association.js
```

O assistente pede credenciais e dados reais sem exibir senhas. Se criar associação mas
falhar ao criar administrador, completar pela interface global; não repetir a criação.
O procedimento ainda não foi testado contra o banco exclusivo. Cadastro de associados
é escrita; consulta financeira deve ser leitura. Validar ambos apenas com registros e
permissões reais autorizados; pagamentos e outras rotas permanecem bloqueados.

## I — PM2 (escrita de configuração de processo; após autorização)

Encerrar antes a execução em primeiro plano, conferir que a porta ficou livre e que
não existe processo `nexora-associacoes-api` de outro proprietário. Somente depois:

```bash
cd /home/servidor-dcnet/apps/associacao-bolepix
pm2 start ecosystem.config.cjs --only nexora-associacoes-api
pm2 describe nexora-associacoes-api
curl --fail --silent --show-error http://127.0.0.1:3060/health
```

Não usar `pm2 save`, `restart all` ou comando que modifique outros processos. A
configuração padrão mantém o login global desabilitado; habilitação posterior exige
procedimento e autorização específicos.

## J — Rollback

Parar somente o processo desta API, se criado nesta operação:

```bash
pm2 stop nexora-associacoes-api
```

Restaurar o `.env` cifrado para arquivo temporário privado, conferir SHA-256 do backup,
conteúdo, proprietário e modo sem exibir segredos, e substituir atomicamente apenas
após autorização. O banco só pode ser restaurado com plano específico e destino
verificado; `mongorestore` sobre uma base existente pode sobrescrever dados. Não usar
27017. Reverter código e build somente com referência aprovada e backups preservados.
