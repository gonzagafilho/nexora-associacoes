#!/usr/bin/env python3
import os, pathlib, subprocess, tempfile, shutil, tarfile

repo=pathlib.Path(__file__).resolve().parents[1]
import importlib.util
_fixture_spec=importlib.util.spec_from_file_location('fixture_origens',repo/'tests/backup-origens-seguras.test.py')
_fixture=importlib.util.module_from_spec(_fixture_spec);_fixture_spec.loader.exec_module(_fixture)
fpr='D68A2BC319C27B359BA0ACD409B2CD3733A8D512'
with tempfile.TemporaryDirectory() as td:
 b=pathlib.Path(td); out=b/'out'; out.mkdir(mode=0o700); sec=b/'secrets'; sec.mkdir(); bins=b/'bin'; bins.mkdir()
 for n in ('backup-associacoes-common.sh','backup-config-associacoes.sh','backup-mongo-associacoes.sh','backup-caminhos-seguros.py'):
  s=(repo/'scripts'/n).read_text().replace('/root/.secrets/nexora-associacoes',str(sec))
  if n=='backup-caminhos-seguros.py':
   s=s.replace("root = abrir_diretorio_seguro('/var/backups/nexora-associacoes', modo_final=0o700)",f"root = abrir_diretorio_seguro('/out', uid=os.getuid(), gid=os.getgid(), modo_final=0o700, base_fd=os.open({str(b)!r}, os.O_RDONLY | os.O_DIRECTORY))")
  if n.endswith('.sh'):
   s=s.replace('/root/nexora-backup-revisado',str(b))
   s=s.replace('/usr/bin/python3 -I "$ADMIN_DIR/backup-admin-associacoes.py" --verificar','/usr/bin/true')
   for cmd in ('id','gpg','mongodump','tar'):
    s=s.replace('/usr/bin/'+cmd,str(bins/cmd))
  (b/n).write_text(s)
 _fixture.preparar_fixture(repo,b,b,sec)
 def mock(name,code):
  p=bins/name; p.write_text('#!/bin/bash\n'+code+'\n'); p.chmod(0o700)
 mock('id','echo 0')
 mock('tar','if [[ ${SWAP_ROOT:-0} == 1 ]]; then mv -- "$TEST_OUT" "$TEST_OUT-movido"; mkdir -m 700 -- "$TEST_OUT"; fi; printf dados-ficticios; [[ ${FAIL_SOURCE:-0} == 0 ]]')
 mock('mongodump','printf archive-ficticio; [[ ${FAIL_SOURCE:-0} == 0 ]]')
 mock('gpg', '''if [[ $* == *--list-keys* ]]; then
 printf 'pub:u:4096:1:abc:1::::::sc:\\nfpr:::::::::D68A2BC319C27B359BA0ACD409B2CD3733A8D512:\\nsub:u:4096:1:def:1::::::e:\\n'
else
 [[ ${FAIL_CRYPT:-0} == 0 ]] || exit 1
 cat
fi''')
 (sec/'backup.json').write_text('{"username":"nexora_associacoes_backup","password":"ficticia"}')
 env=os.environ.copy(); env['NEXORA_ADMIN_AUTORIZADO']='1'; env['PATH']=str(bins)+':'+env['PATH']; env['BACKUP_ROOT']=str(b/'desvio'); env['TEST_OUT']=str(out)
 checks=0
 def check(name,v):
  global checks
  checks+=1; print(('OK ' if v else 'FALHOU ')+name,flush=True)
  if not v: raise SystemExit(1)
 def run(n,arg,extra=None):
  e=env.copy(); e.update(extra or {})
  return subprocess.run(['bash',str(b/n),arg],input=fpr+'\n',text=True,capture_output=True,env=e)
 for script,arg,prefix in [('backup-config-associacoes.sh','--confirmar-backup','config-'),('backup-mongo-associacoes.sh','--writes-paused','mongo-')]:
  p=run(script,arg); dirs=list(out.glob(prefix+'*'))
  check(prefix+' publicação integrada',p.returncode==0 and len(dirs)==1)
  d=dirs[0]; files=list(d.glob('*.gpg'))
  check(prefix+' arquivo cifrado e permissões',len(files)==1 and files[0].stat().st_mode&0o777==0o600 and d.stat().st_mode&0o777==0o700)
  check(prefix+' checksum',subprocess.run(['sha256sum','-c','SHA256SUMS'],cwd=d,capture_output=True).returncode==0)
  check(prefix+' estado pendente','AGUARDANDO_VALIDACAO_EXTERNA' in (d/'MANIFESTO.txt').read_text())
  if prefix=='config-':
   with tarfile.open(files[0], 'r:') as tar:
    expected=['fake.env']+[str(sec/name).lstrip('/') for name in ('admin.json','app.json','backup.json','mongod.conf','mongod.service')]
    check('TAR integrado possui as seis origens fictícias',tar.getnames()==expected)
    check('conteúdo das seis origens legível',all(tar.extractfile(n).read() for n in expected))
    st=(b/'fake.env').stat(); ti=tar.getmember('fake.env')
    check('metadados do env do descritor no TAR',ti.uid==st.st_uid and ti.gid==st.st_gid and ti.mode==(st.st_mode&0o777) and abs(ti.mtime-st.st_mtime)<0.000001)
  before=set(out.iterdir()); p=run(script,arg,{'FAIL_SOURCE':'1'})
  check(prefix+' falha remove parcial e preserva anterior',p.returncode!=0 and set(out.iterdir())==before and 'publicado' not in p.stdout)
  p=run(script,arg,{'FAIL_CRYPT':'1'})
  check(prefix+' falha cifra sem publicação',p.returncode!=0 and set(out.iterdir())==before)
 for source in [b/'fake.env']+[sec/name for name in ('admin.json','app.json','backup.json','mongod.conf','mongod.service')]:
  held=source.with_name(source.name+'.preservado'); source.rename(held); before=set(out.iterdir())
  p=run('backup-config-associacoes.sh','--confirmar-backup')
  check('falha individual da origem '+source.name,p.returncode!=0 and set(out.iterdir())==before and 'ficticia' not in p.stdout+p.stderr)
  held.rename(source)
 credential=sec/'backup.json';held=sec/'backup.json.preservado';credential.rename(held);before=set(out.iterdir())
 p=run('backup-mongo-associacoes.sh','--writes-paused')
 check('falha de credencial Mongo não publica e limpa temporário',p.returncode!=0 and set(out.iterdir())==before and not list(sec.glob('.dump-config-*')) and 'ficticia' not in p.stdout+p.stderr)
 held.rename(credential)
 check('variável de destino ignorada',not (b/'desvio').exists())
 check('credencial temporária removida',not list(sec.glob('.dump-config-*')))
 p=run('backup-config-associacoes.sh','--confirmar-backup',{'SWAP_ROOT':'1'})
 moved=b/'out-movido'
 check('substituição concorrente não redireciona publicação',p.returncode==0 and not list(out.iterdir()) and len(list(moved.glob('config-*'))) >= 2)
 check('backups anteriores preservados após substituição',len(list(moved.glob('mongo-*'))) == 1)

 print('Total:',checks)
