#!/usr/bin/env python3
import json, os, pathlib, shutil, signal, subprocess, tempfile

repo = pathlib.Path(__file__).resolve().parents[1]
import importlib.util
_fixture_spec=importlib.util.spec_from_file_location('fixture_origens',repo/'tests/backup-origens-seguras.test.py')
_fixture=importlib.util.module_from_spec(_fixture_spec);_fixture_spec.loader.exec_module(_fixture)
fpr = 'D68A2BC319C27B359BA0ACD409B2CD3733A8D512'
password = 'SENHA_FICTICIA_NAO_USAR_4931'
count = 0
with tempfile.TemporaryDirectory() as t:
    base = pathlib.Path(t); bin = base/'bin'; bin.mkdir(); out = base/'out'; out.mkdir(); secrets = base/'secrets'; secrets.mkdir()
    for n in ('backup-associacoes-common.sh', 'backup-mongo-associacoes.sh', 'backup-caminhos-seguros.py'):
        s = (repo/'scripts'/n).read_text().replace('/home/servidor-dcnet/backups/nexora-associacoes', str(out)).replace('/root/.secrets/nexora-associacoes', str(secrets))
        if n == 'backup-caminhos-seguros.py':
            s=s.replace("root = abrir_diretorio_seguro('/var/backups/nexora-associacoes', modo_final=0o700)", f"root = os.open({str(out)!r}, os.O_RDONLY | os.O_DIRECTORY)")
            s=s.replace('        import hashlib\n', """        import hashlib
        _digest_original = hashlib.file_digest
        _digest_calls = [0]
        def _digest_simulado(*a, **kw):
            _digest_calls[0] += 1
            if os.environ.get('FAIL_SUM') == ('generate' if _digest_calls[0] == 1 else 'verify'):
                raise OSError('falha checksum simulada')
            return _digest_original(*a, **kw)
        hashlib.file_digest = _digest_simulado
""")
        if n.endswith('.sh'):
            s=s.replace('/root/nexora-backup-revisado',str(base))
            s=s.replace('/usr/bin/python3 -I "$ADMIN_DIR/backup-admin-associacoes.py" --verificar','/usr/bin/true')
            for cmd in ('id','gpg','mongodump'):
                s=s.replace('/usr/bin/'+cmd,str(bin/cmd))
        (base/n).write_text(s)
    _fixture.preparar_fixture(repo,base,base,secrets)
    def mock(n, body):
        p=bin/n; p.write_text('#!/bin/bash\n'+body+'\n'); p.chmod(0o700)
    mock('id', 'echo 0')
    mock('gpg', '''if [[ $* == *--list-keys* ]]; then
 printf 'pub:u:4096:1:abc:1::::::sc:\\nfpr:::::::::D68A2BC319C27B359BA0ACD409B2CD3733A8D512:\\nsub:u:4096:1:def:1::::::e:\\n'; exit 0
fi
if [[ ${FAIL_CRYPT:-0} == 1 ]]; then head -c 3; exit 1; fi
cat''')
    mock('mongodump', '''printf '%s\\n' "$@" > "$TEST_BASE/args"
[[ $1 == --config && $3 == --db && $4 == nexora_associacoes && $# == 7 ]] || exit 90
[[ $(stat -c %a "$2") == 600 ]] || exit 91
cp "$2" "$TEST_BASE/config_seen"
case ${DUMP_MODE:-ok} in
 before) exit 2;;
 partial) printf partial; exit 3;;
 term) kill -TERM "$PPID"; exit 4;;
 int) kill -INT "$PPID"; exit 4;;
 *) printf simulated-archive;;
esac''')
    mock('sha256sum', '''if [[ ${FAIL_SUM:-} == generate && $1 != -c ]]; then exit 1; fi
if [[ ${FAIL_SUM:-} == verify && $1 == -c ]]; then exit 1; fi
exec /usr/bin/sha256sum "$@"''')
    env = os.environ.copy(); env['NEXORA_ADMIN_AUTORIZADO']='1'; env.update(PATH=str(bin)+':'+env['PATH'], TEST_BASE=str(base))
    (secrets/'backup.json').write_text(json.dumps({'username':'nexora_associacoes_backup','password':password}))
    old=out/'backup-anterior'; old.mkdir(); (old/'protegido').write_text('preservado')
    def run(extra=None, args=None):
        e=env.copy(); e.update(extra or {})
        return subprocess.run(['bash',str(base/'backup-mongo-associacoes.sh')]+(args or ['--writes-paused']), input=fpr+'\n', text=True, capture_output=True, env=e)
    def check(name, condition):
        global count
        count += 1
        print(('OK' if condition else 'FALHOU')+' '+name, flush=True)
        if not condition: raise SystemExit(1)
    def clean(): return not list(secrets.glob('.dump-config-*')) and not list(out.glob('.mongo-*'))
    def only_old(): return sorted(p.name for p in out.iterdir()) == ['backup-anterior']
    def failure(name, extra):
        p=run(extra)
        check(name, p.returncode != 0 and clean() and only_old() and 'Backup cifrado publicado:' not in p.stdout and password not in p.stdout+p.stderr)
    failure('mongodump falha antes dos dados', {'DUMP_MODE':'before'})
    failure('mongodump falha após dados parciais', {'DUMP_MODE':'partial'})
    failure('cifragem falha após dados parciais', {'FAIL_CRYPT':'1'})
    failure('falha geração checksum', {'FAIL_SUM':'generate'})
    failure('falha verificação checksum', {'FAIL_SUM':'verify'})
    failure('SIGTERM', {'DUMP_MODE':'term'})
    failure('SIGINT', {'DUMP_MODE':'int'})
    p=run(); dirs=[p for p in out.iterdir() if p.name.startswith('mongo-')]
    check('sucesso e remoção da credencial', p.returncode == 0 and clean() and len(dirs)==1)
    cfg=(base/'config_seen').read_text(); args=(base/'args').read_text(); logs=p.stdout+p.stderr
    check('configuração temporária 600', (base/'config_seen').stat().st_mode & 0o777 == 0o600)
    check('senha ausente dos argumentos e logs', password not in args+logs)
    check('destino fixo exato', 'mongodb://nexora_associacoes_backup@127.0.0.1:27018/nexora_associacoes?authSource=nexora_associacoes&directConnection=true' in cfg and '--db\nnexora_associacoes\n' in args)
    manifest=(dirs[0]/'MANIFESTO.txt').read_text()
    check('manifesto pendente e sem senha', 'estado_validacao=AGUARDANDO_VALIDACAO_EXTERNA' in manifest and password not in manifest)
    check('backup anterior preservado', (old/'protegido').read_text()=='preservado')
    shutil.rmtree(dirs[0])
    p=run({'MONGODB_URI':'mongodb://evil:1/outro','MONGO_HOST':'evil','MONGO_PORT':'27017','MONGO_DB':'outro','MONGO_USER':'outro'})
    cfg=(base/'config_seen').read_text()
    check('variáveis de ambiente não alteram destino', p.returncode==0 and '127.0.0.1:27018/nexora_associacoes' in cfg and 'evil' not in cfg)
    for d in out.glob('mongo-*'): shutil.rmtree(d)
    external=base/'externo.conf'; external.write_text('ficticio')
    args_file=base/'args'
    if args_file.exists(): args_file.unlink()
    p=run(args=['--gerar-fluxo','--writes-paused',str(external)])
    check('configuração interna externa recusada antes do dump',p.returncode != 0 and not args_file.exists())
    p=run(args=['--writes-paused','--host','evil:27017'])
    check('argumentos extras recusados antes do dump', p.returncode != 0 and only_old())
    (secrets/'backup.json').write_text(json.dumps({'username':'outro','password':password,'host':'evil','port':27017,'database':'outro'}))
    failure('usuário não autorizado recusado', {})
    (secrets/'backup.json').write_text(json.dumps({'username':'nexora_associacoes_backup','password':password,'host':'evil','port':27017,'database':'outro'}))
    p=run(); cfg=(base/'config_seen').read_text()
    check('host porta e banco externos ignorados', p.returncode==0 and '127.0.0.1:27018/nexora_associacoes' in cfg and 'evil' not in cfg)
    print(f'Total: {count} testes')
