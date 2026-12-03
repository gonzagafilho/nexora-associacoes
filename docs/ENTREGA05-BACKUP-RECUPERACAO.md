# Entrega 05 — backup e recuperação

Estado inicial dos conjuntos novos: **AGUARDANDO_VALIDACAO_EXTERNA**. SHA-256 só detecta alterações em relação ao checksum recebido; não autentica a origem e não demonstra recuperação. Confirme o fingerprint por canal independente. A validação externa de descriptografia e estrutura também não é teste de restauração. Conserve seus registros externos junto ao conjunto, sem alterar o manifesto original. Backups anteriores permanecem intactos, inclusive os que não contêm os dois arquivos de infraestrutura adicionados nesta entrega.

Os scripts conferem fingerprint exato e subchave pública de criptografia não revogada, desabilitada ou expirada, geram fluxo cifrado, conferem SHA256SUMS e publicam diretório completo por renomeação no mesmo filesystem. Arquivos e diretórios têm modos 600 e 700. Falhas normais removem o diretório parcial e a configuração temporária; interrupção abrupta, SIGKILL ou queda de energia podem deixá-los. Examine manualmente diretórios ocultos `.config-*`, `.mongo-*` e arquivos `.dump-config-*` antes de removê-los, depois de confirmar que nenhum backup está em execução. Não apague conjuntos anteriores. O código sincroniza arquivos e diretórios; falha depois da renomeação é informada como publicação sem persistência confirmada. Isso não garante persistência absoluta diante de todas as falhas de hardware.

## Evidências fornecidas pelo administrador

O administrador informou que conferiu proprietários, permissões e ACLs de seis diretórios administrativos: **6/6 aprovados**. Informou a instalação dos sete arquivos revisados em `/root/nexora-backup-revisado`, com diretório root:root 700 e arquivos root:root 600; conferência dos sete hashes SHA256; instalação do manifesto `SHA256SUMS`; e verificação administrativa aprovada. Os resultados informados incluem `INSTALACAO_ADMINISTRATIVA_OK` e `VERIFICACAO_ADMINISTRATIVA_OK`.

O administrador informou que executou duas vezes, com sucesso, o teste real de redução de privilégios com arquivos fictícios: **VALIDADO_COM_ARQUIVOS_FICTICIOS**. Também informou que criou `/var/backups/nexora-associacoes`, conferiu root:root e modo 700 e validou o destino por descritores, com resultado `DESTINO_BACKUP_VALIDADO_OK`. São evidências fornecidas pelo administrador; esta atualização não acessou `/root` nem verificou novamente a instalação.

Esses resultados não comprovam recuperação integral. O teste de socket Unix ficou bloqueado no sandbox; a configuração temporária MongoDB é criada com `mktemp` após validação do diretório. A integração real com `mongodump`, a geração dos backups definitivos, a validação externa dos novos conjuntos e uma restauração efetiva permanecem não executadas ou pendentes. A pausa contínua de escritas depende de confirmação operacional.

## Execução futura, somente após autorização

A instalação administrativa e o destino definitivo foram concluídos conforme informado pelo administrador. Não execute backups reais até autorização específica.

O administrador deve suspender e manter suspensas **todas** as escritas na instância dedicada durante todo o dump. Ausência momentânea de conexões não prova essa condição. Execute a cópia protegida revisada como root, conforme abaixo; informe o fingerprint `D68A2BC319C27B359BA0ACD409B2CD3733A8D512` em ambos os prompts:

O procedimento abaixo é uma referência para instalação ou reconstrução futura, caso seja necessária e autorizada; não é necessário repeti-lo agora. Ele deve começar em um shell root confiável já iniciado sem variáveis de carregamento hostis. A fronteira de segurança começa antes de iniciar qualquer interpretador: limpar variáveis depois que Bash ou o carregador dinâmico já executou não desfaz código carregado. Não execute diretamente arquivos do repositório com privilégios root.

```bash
# Em shell root confiável, após conferir /root e seus ancestrais e ACLs:
cd /home/servidor-dcnet/apps/associacao-bolepix
[ ! -e /root/nexora-backup-revisado ] && [ ! -L /root/nexora-backup-revisado ] || exit 1
/usr/bin/install -d -o root -g root -m 700 /root/nexora-backup-revisado
/usr/bin/install -o root -g root -m 600 scripts/backup-admin-associacoes.py scripts/backup-associacoes-common.sh scripts/backup-config-associacoes.sh scripts/backup-mongo-associacoes.sh scripts/backup-caminhos-seguros.py scripts/backup-origens-seguras.py tests/backup-reducao-privilegios.manual.py /root/nexora-backup-revisado/
# Revise integralmente as cópias protegidas após a instalação.
/usr/bin/less /root/nexora-backup-revisado/backup-admin-associacoes.py /root/nexora-backup-revisado/backup-associacoes-common.sh /root/nexora-backup-revisado/backup-config-associacoes.sh /root/nexora-backup-revisado/backup-mongo-associacoes.sh /root/nexora-backup-revisado/backup-caminhos-seguros.py /root/nexora-backup-revisado/backup-origens-seguras.py /root/nexora-backup-revisado/backup-reducao-privilegios.manual.py
cd /root/nexora-backup-revisado
umask 077
/usr/bin/sha256sum backup-admin-associacoes.py backup-associacoes-common.sh backup-config-associacoes.sh backup-mongo-associacoes.sh backup-caminhos-seguros.py backup-origens-seguras.py backup-reducao-privilegios.manual.py > SHA256SUMS
/usr/bin/chmod 600 SHA256SUMS
/usr/bin/sha256sum -c SHA256SUMS
```

O manifesto deve ser gerado depois da revisão, sob root e no diretório protegido. Ele detecta alterações em relação à revisão; não é uma assinatura independente e não protege contra alteração por root. A preparação também pressupõe que `/root` e o caminho instalado não tenham ACLs nem links indevidos; o ponto de entrada recusa tais condições. Qualquer alteração posterior exige nova revisão e novo manifesto.

Somente após autorização e em shell root confiável, com as escritas suspensas continuamente durante o segundo comando:

```bash
unset BASH_ENV ENV PYTHONPATH PYTHONHOME LD_PRELOAD LD_LIBRARY_PATH
/usr/bin/env -i /usr/bin/python3 -I /root/nexora-backup-revisado/backup-admin-associacoes.py config
/usr/bin/env -i /usr/bin/python3 -I /root/nexora-backup-revisado/backup-admin-associacoes.py mongo --writes-paused
```

O ponto de entrada confere proprietário, modos, ACLs e manifesto, troca para `/` e passa uma lista fixa de variáveis aos scripts. Os scripts aceitam o caminho administrativo protegido e verificam novamente o manifesto antes de carregar a biblioteca. Os checks e a variável de coordenação não substituem o início em ambiente limpo nem protegem contra root malicioso.

O comando MongoDB usa somente 127.0.0.1:27018, banco e authSource `nexora_associacoes`, usuário `nexora_associacoes_backup`, mongodump archive/gzip e configuração temporária 600. A opção é declaração do operador, não mecanismo de bloqueio de escritas. O conjunto publicado informa nome e data UTC, tamanho, checksum, fingerprint e estado. Revise o espaço disponível e preserve a cópia externa. Não há política de exclusão automática.

## Transferência e validação no Windows

Com VeraCrypt montado normalmente em L:, GPG 2.5.24 e chaveiro separado em L:\TESTE-RECUPERACAO, confirme espaço, integridade do volume e capacidade de gravação antes de transferir. Se houver falha de gravação, interrompa, remonte normalmente, investigue e recomece em nova pasta; não considere uma cópia parcial válida. Use SSH com chave de host verificada e conta autorizada. Os diretórios locais são root-only: o administrador deve disponibilizar **somente os conjuntos cifrados** numa área temporária de leitura restrita para a conta SCP, e removê-la após conferência, sem expor arquivos originais ou chave privada. Não copie a chave privada do servidor.

No PowerShell, substitua os exemplos pelos caminhos reais de staging e nomes únicos impressos pelos scripts; crie pastas novas por conjunto, sem sobrescrita:

```powershell
$cfg = 'L:\CONFIGURACOES\config-YYYYMMDDTHHMMSSZ-ID'
$db = 'L:\MONGODB\mongo-YYYYMMDDTHHMMSSZ-ID'
if ((Test-Path $cfg) -or (Test-Path $db)) { throw 'Destino já existe' }
New-Item -ItemType Directory -Path $cfg,$db | Out-Null
scp -P 2222 -r servidor-dcnet@servidor:/caminho/staging/config-YYYYMMDDTHHMMSSZ-ID/. $cfg
if ($LASTEXITCODE -ne 0) { throw 'Falha SCP configuração' }
scp -P 2222 -r servidor-dcnet@servidor:/caminho/staging/mongo-YYYYMMDDTHHMMSSZ-ID/. $db
if ($LASTEXITCODE -ne 0) { throw 'Falha SCP MongoDB' }
foreach ($dir in @($cfg,$db)) {
  $line = Get-Content -LiteralPath (Join-Path $dir 'SHA256SUMS') -TotalCount 1
  if ($line -notmatch '^([a-fA-F0-9]{64})  ([a-zA-Z0-9._-]+)$') { throw 'SHA256SUMS inválido' }
  $expected = $Matches[1]; $file = $Matches[2]
  if ((Get-FileHash -Algorithm SHA256 -LiteralPath (Join-Path $dir $file)).Hash -ne $expected) { throw 'Checksum divergente' }
}
```

Compare o checksum com o valor obtido por canal independente do servidor. Em sessão privada, com GnuPG e chave privada já disponíveis no Windows, descriptografe para arquivos temporários **dentro do VeraCrypt**; GPG solicitará a senha interativamente. Não imprima nem extraia credenciais. Mantenha uma segunda cópia física independente, cifrada e periodicamente conferida. O exemplo requer `tar.exe` e PowerShell com .NET; verifique o código de saída e a lista de nomes esperados. A verificação do gzip percorre o fluxo todo e confere sua integridade, mas não interpreta a estrutura interna do archive MongoDB nem garante que seja restaurável. Portanto a validação estrutural completa do MongoDB permanece pendente: exige ferramenta capaz de interpretar o archive ou uma restauração de teste em destino autorizado; não registre essa etapa como concluída somente pelo gzip.

```powershell
$ct = Join-Path $cfg 'verificacao-temporaria.tar'
$mt = Join-Path $db 'verificacao-temporaria.archive.gz'
if ((Test-Path $ct) -or (Test-Path $mt)) { throw 'Temporário já existe' }
try {
  gpg --homedir 'L:\TESTE-RECUPERACAO' --no-random-seed-file --output $ct --decrypt (Join-Path $cfg 'configuracoes.tar.gpg')
  if ($LASTEXITCODE -ne 0) { throw 'Falha GPG configuração' }
  $names = @(tar.exe -tf $ct)
  if ($LASTEXITCODE -ne 0) { throw 'Tar inválido' }
  $expected = @('home/servidor-dcnet/apps/associacao-bolepix/backend/.env','root/.secrets/nexora-associacoes/admin.json','root/.secrets/nexora-associacoes/app.json','root/.secrets/nexora-associacoes/backup.json','etc/mongod-nexora-associacoes.conf','etc/systemd/system/mongod-nexora-associacoes.service')
  if ($names.Count -ne $expected.Count -or (Compare-Object $names $expected)) { throw 'Conteúdo tar inesperado' }
  gpg --homedir 'L:\TESTE-RECUPERACAO' --no-random-seed-file --output $mt --decrypt (Join-Path $db 'nexora-associacoes.archive.gz.gpg')
  if ($LASTEXITCODE -ne 0) { throw 'Falha GPG MongoDB' }
  $f = [IO.File]::OpenRead($mt)
  try { $z = [IO.Compression.GZipStream]::new($f,[IO.Compression.CompressionMode]::Decompress); try { $z.CopyTo([IO.Stream]::Null) } finally { $z.Dispose() } } finally { $f.Dispose() }
} finally { Remove-Item -LiteralPath $ct,$mt -Force -ErrorAction SilentlyContinue }
```

Após sucesso, registre data UTC, operador, identificação do conjunto, checksum conferido e `DESCRIPTOGRAFIA_E_TAR_VERIFICADOS; GZIP_VERIFICADO; ESTRUTURA_MONGODB_PENDENTE; RESTAURACAO_NAO_TESTADA` em registro externo protegido. Remoção de temporários não garante apagamento físico; arquivos e metadados permanecem sujeitos às propriedades do volume e do Windows. Se houver interrupção, remova os temporários antes de desmontar o volume. Para teste efetivo, obtenha autorização específica e restaure em destino isolado aprovado, conferindo coleções, índices, contagens e relações; nunca use 27017 ou produção como teste.

## Reconstrução da instância dedicada

Arquivos incluídos: `.env` do backend, três JSON exclusivos `admin`, `app`, `backup`, configuração mongod e unit systemd dedicados. Configuração observada: MongoDB 7.0.37; usuário/grupo `mongodb-associacoes`; dados `/var/lib/mongodb-nexora-associacoes`, logs `/var/log/mongodb-nexora-associacoes/mongod.log`; bind 127.0.0.1, porta 27018, socket Unix desabilitado, authorization enabled, cache WiredTiger 0.5 GB. Diretórios de dados e log devem pertencer ao usuário/grupo dedicados e permitir acesso somente ao necessário; segredos root-only 600, diretórios de segredos 700. Confira proprietários e modos originais em inventário seguro antes da reconstrução; o tar preserva metadados dos arquivos, não o estado completo dos diretórios.

Com autorização específica, infraestrutura isolada e versão compatível previamente disponível, provisionar usuário/grupo e diretórios dedicados, restaurar apenas os seis arquivos em local protegido, revisar seus conteúdos sem exibí-los, aplicar proprietários e modos adequados e instalar config/unit dedicados. Revisar paths, bind, porta, autenticação e colisões antes de qualquer partida. Nunca substituir a configuração ou serviço da instância 27017. Dados do diretório WiredTiger não estão no backup de configuração; devem ser recuperados do archive por procedimento autorizado.

O dump da base de aplicação não recupera necessariamente usuários administrativos. Planeje recriação segura usando os JSON recuperados, sem colocá-los em argumentos, logs ou histórico: em instância nova isolada, com acesso local controlado, aplique o procedimento de bootstrap do MongoDB compatível com a versão e crie primeiro o administrador de `admin` usando entrada privada; em seguida autentique-o e recrie as identidades de aplicação e backup no banco `nexora_associacoes`, com privilégios mínimos revisados a partir do inventário autorizado. A exceção localhost depende de não existirem usuários ou papéis e não deve ser presumida em instância existente. Valide autenticação e permissões em sessão privada; registre papéis e banco de autenticação antes de um desastre. Os JSON não são evidência suficiente dos papéis atuais. A restauração do archive e qualquer alteração de usuários exigem plano e autorização separados.

## Testes, limitações e rollback

`bash -n`, `bash tests/backup-associacoes.test.sh` e `python3 tests/backup-mongo-simulacao.py` executam verificações e simulações sem acessar MongoDB ou segredos reais. As simulações substituem GPG e tar; não demonstram integração com a chave real, mongodump real, SCP, Windows ou restauração. As simulações de destino inspecionam a configuração e os argumentos capturados pelo mongodump fictício, inclusive tentativas de alteração; não conectam a banco. A pausa depende do operador. Sinais SIGINT e SIGTERM são tratados e testados com processos simulados. A limpeza não é garantida em SIGKILL ou falha da máquina.

Rollback do código: após revisão e autorização, restaurar somente os scripts modificados a partir do commit anterior e retirar os novos arquivos desta entrega, preservando backups e dados. Não reiniciar serviços ou restaurar dados como parte desse rollback. Documentos operacionais anteriores descrevem fluxo histórico de descriptografia local; esta entrega prevalece para os scripts atuais.

A leitura do `.env` ocorre em processo filho que tenta remover grupos e privilégios antes de abrir o arquivo. As demais origens são abertas por descritores sem seguir links. Alterações simultâneas detectáveis por tamanho ou metadados durante a leitura causam falha; isso não garante um snapshot consistente contra todas as alterações concorrentes. A troca real de identidade e capacidades não foi testada no sandbox; o administrador informou duas execuções bem-sucedidas do teste privilegiado com arquivos fictícios fora dele.

Estado informado pelo administrador: VALIDADO_COM_ARQUIVOS_FICTICIOS. Para eventual repetição futura, somente após revisão e autorização específicas, execute a cópia incluída no manifesto usando o ponto de entrada administrativo em ambiente limpo: `/usr/bin/env -i /usr/bin/python3 -I /root/nexora-backup-revisado/backup-admin-associacoes.py --teste-privilegios`. O manifesto das cópias deve ter sido criado após revisão como descrito acima. O TAR registra UID, GID, modo e data de modificação do `.env` a partir do descritor aberto sem privilégios; na recuperação, verifique esses metadados e restaure proprietário e grupo autorizados.
