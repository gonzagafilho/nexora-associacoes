# Etapa 02 — preparação operacional, ativação bloqueada

Não executar comandos de escrita, provisionamento ou partida enquanto os controles
críticos e a autorização operacional não estiverem concluídos. Este roteiro é uma
preparação, não uma aprovação de produção. Foram adicionados endpoints de plataforma,
limitação persistente, auditoria separada e revogação por versão; ainda faltam testes
integrados autorizados, revisão de segurança por rota e recuperação do SUPERADMIN.
A auditoria histórica anterior permanece no documento antigo, com seu limite original.
O login global deve
continuar desabilitado. Não criar associações por signup público ou seed.

## Pré-verificações sem escrita

```bash
command -v gpg
command -v mongodump
command -v mongorestore
cd /home/servidor-dcnet/apps/associacao-bolepix/backend
node src/scripts/prepare-indexes.js
```

A listagem está restrita aos modelos prioritários. Examinar índice por índice e
verificar conflitos com dados existentes antes de qualquer aplicação; o ensaio de
listagem não comprova conexão, privilégios nem criação. Não conectar ao banco antigo.

## Backup futuro, após autorização

Seguir a seção de GPG e preservação cifrada do `.env` e das três credenciais em
`docs/OPERACAO-MONGODB-ASSOCIACOES.md`: verificar o fingerprint por canal independente,
validar recuperação da chave privada e descriptografar integralmente a cópia cifrada.
O exemplo de configuração nesse documento também altera `.env`: não executá-lo até
que a alteração operacional tenha sido autorizada. Fazer cópia externa e conferir
SHA-256 fora do servidor antes de qualquer mudança. Nunca imprimir credenciais.

Com todas as escritas no MongoDB exclusivo interrompidas e após autorização, o backup
da base pode ser feito com:

```bash
cd /home/servidor-dcnet/apps/associacao-bolepix
sudo ./scripts/backup-mongo-associacoes.sh --writes-paused
```

O script cifra em fluxo, testa descriptografia e gera SHA-256. Registrar o caminho,
validar a cópia externa e testar restauração apenas em destino explicitamente
autorizado, sem usar o MongoDB original. Não há teste de restauração executado.

## Índices, provisionamento e processo — somente após desbloqueio e autorização

A configuração de `MONGO_URI` deve apontar para a credencial da aplicação, codificada
para URI, em `127.0.0.1:27018/nexora_associacoes?authSource=nexora_associacoes`.
O procedimento proposto de preservação e configuração está em
`docs/OPERACAO-MONGODB-ASSOCIACOES.md`. Validar a identidade do serviço e testar a
conexão com privilégios mínimos antes de gravar. Gerar `JWT_SECRET` aleatório com
pelo menos 32 bytes de entropia usando ferramenta criptográfica; escrevê-lo por
processo local em arquivo de modo 0600, sem imprimi-lo, e preservar cifradamente.
Não substituir chaves já usadas para criptografar dados existentes.

Após backup recuperável, revisão de índices e autorização explícita, os comandos
existentes são:

```bash
cd /home/servidor-dcnet/apps/associacao-bolepix/backend
NEXORA_INDEX_APPLY_CONFIRM=nexora_associacoes:27018 node src/scripts/prepare-indexes.js --apply
NEXORA_PROVISION_CONFIRM=FIRST_PLATFORM_ADMIN node src/scripts/provision-platform-admin.js
```

O segundo comando exige terminal interativo e senha sem eco; o identificador único
impede duplicação do primeiro SUPERADMIN. O teste concorrente com MongoDB e a
recuperação segura desse acesso ainda não foram validados. Não habilitar o login global.

Após implementar e testar os controles pendentes e receber autorização de partida,
a configuração destinada apenas a esta aplicação está em `ecosystem.config.cjs`.
Antes de qualquer comando PM2, conferir proprietário, usuário do processo, porta 3060,
variáveis e ausência de processo existente; não utilizar comandos que salvem ou
reiniciem todos os processos. A validação local de saúde preparada é:

```bash
curl --fail --silent --show-error http://127.0.0.1:3060/health
```

Não há ainda procedimento seguro completo para cadastrar a primeira associação,
usuário real, autenticar, validar associados e financeiro: as operações de plataforma
e os testes de autorização correspondentes devem ser concluídos antes de elaborar os
comandos finais. Não iniciar PM2 nem a API para contornar essas pendências.

## Atualização da entrega 03.1

A recuperação presencial foi preparada em `src/scripts/recover-platform-admin.js`.
Somente após autorização operacional, API parada, backup recuperável e terminal
privado, executar a partir de `backend`:

```bash
NEXORA_RECOVERY_CONFIRM=OFFLINE_SUPERADMIN_RECOVERY node src/scripts/recover-platform-admin.js
```

O script reserva a porta 3060 em dual stack antes de acessar o banco e a mantém
reservada até o fim. Se a reserva falhar, cancela. O operador deve ainda conferir
processos em outros namespaces ou executados com outra configuração de porta. A
senha é digitada sem eco e as sessões anteriores são revogadas. A auditoria
é gravada antes e depois da alteração; se a segunda gravação falhar, a senha pode já
ter sido alterada e o estado deve ser verificado pelo administrador.

O limite de tentativas usa `AuthAttempt` e depende do índice TTL, e o identificador
da associação depende de índice único em `Tenant.slug`. Antes da aplicação dos índices,
verificar em modo somente leitura se existem identificadores duplicados e examinar
conflitos com índices anteriores. O teste de concorrência é opcional e só aceita
confirmação explícita e uma base descartável cujo nome começa com
`nexora_associacoes_test_`; recusa as portas 27017 e 27018. Não executar esse teste
contra produção. Os testes integrados completos de isolamento e a validação de
restauração continuam pendentes, assim como a revisão integral das permissões.

A seleção da chave GPG recuperável e do destino externo é decisão do administrador;
não há chave ou destino de recuperação escolhido nesta etapa. O procedimento anterior
não foi executado nem validado por restauração. Sem essas decisões e comprovações, não
iniciar a API, aplicar índices ou provisionar contas.
