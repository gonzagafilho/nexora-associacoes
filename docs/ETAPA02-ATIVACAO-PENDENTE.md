# Etapa 02 — preparação operacional, ativação bloqueada

Não executar comandos de escrita, provisionamento ou partida enquanto os controles
críticos e a autorização operacional não estiverem concluídos. Este roteiro é uma
preparação, não uma aprovação de produção. A API ainda não oferece as rotas completas
para o SUPERADMIN administrar associações e acessos; a autorização por rota e o
isolamento dos módulos prioritários ainda precisam de testes integrados com dados
reais autorizados. A proteção do login global é em memória, a auditoria tem limite
de 1.000 eventos e não há revogação de sessão de plataforma. O login global deve
continuar desabilitado. Não criar associações por signup público ou seed.

## Pré-verificações sem escrita

```bash
command -v gpg
command -v mongodump
command -v mongorestore
cd /home/servidor-dcnet/apps/associacao-bolepix/backend
node src/scripts/prepare-indexes.js
```

A listagem inclui também modelos de módulos genéricos. Examinar índice por índice e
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
