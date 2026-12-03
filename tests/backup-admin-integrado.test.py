#!/usr/bin/python3
"""Fluxos administrativos com cópias locais e exclusivamente dados fictícios."""
import hashlib
import errno
import importlib.util
import struct
from unittest.mock import patch
import json
import os
import pathlib
import subprocess
import tempfile

repo=pathlib.Path(__file__).resolve().parents[1]
import importlib.util
_fixture_spec=importlib.util.spec_from_file_location('fixture_origens',repo/'tests/backup-origens-seguras.test.py')
_fixture=importlib.util.module_from_spec(_fixture_spec);_fixture_spec.loader.exec_module(_fixture)
fpr='D68A2BC319C27B359BA0ACD409B2CD3733A8D512'
names=('backup-admin-associacoes.py','backup-associacoes-common.sh','backup-config-associacoes.sh','backup-mongo-associacoes.sh','backup-caminhos-seguros.py','backup-origens-seguras.py','backup-reducao-privilegios.manual.py')
count=0

def check(name, ok):
 global count
 count+=1
 print(('OK ' if ok else 'FALHOU ')+name,flush=True)
 if not ok: raise SystemExit(1)

with tempfile.TemporaryDirectory() as t:
 base=pathlib.Path(t); admin=base/'admin'; admin.mkdir(mode=0o700); out=base/'out'; out.mkdir(mode=0o700); sec=base/'secrets'; sec.mkdir(mode=0o700); bins=base/'bin'; bins.mkdir(mode=0o700)
 def mock(name,content):
  p=bins/name; p.write_text('#!/bin/bash\n'+content+'\n'); p.chmod(0o700)
 mock('id','echo 0')
 mock('tar','printf conteudo-ficticio')
 mock('mongodump','printf arquivo-mongo-ficticio')
 mock('gpg',f'''if [[ $* == *--list-keys* ]]; then
 printf 'pub:u:4096:1:abc:1::::::sc:\\nfpr:::::::::{fpr}:\\nsub:u:4096:1:def:1::::::e:\\n'
else
 /usr/bin/python3 -I -c 'import os,json,sys; open(sys.argv[1],"w").write(json.dumps({{"env":dict(os.environ),"cwd":os.getcwd()}}))' "{str(base/'ambiente.json')}"
 cat
fi''')
 (sec/'backup.json').write_text('{"username":"nexora_associacoes_backup","password":"senha-ficticia"}')
 for n in names:
  s=((repo/'tests'/n) if n.endswith('.manual.py') else (repo/'scripts'/n)).read_text()
  if n=='backup-admin-associacoes.py':
   s=s.replace("ADMIN = '/root/nexora-backup-revisado'",'ADMIN = '+repr(str(admin)))
   s=s.replace("os.open('/', os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)",'os.open('+repr(str(base))+', os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)')
   s=s.replace("for component in ('', 'root', 'nexora-backup-revisado'):","for component in ('', 'admin'):")
   s=s.replace("component == 'nexora-backup-revisado'","component == 'admin'")
   s=s.replace('st.st_uid != 0 or st.st_gid != 0','st.st_uid != os.getuid() or st.st_gid != os.getgid()')
   s=s.replace('os.geteuid() != 0','os.geteuid() != os.getuid()')
  elif n.endswith('.sh'):
   s=s.replace('/root/nexora-backup-revisado',str(admin)).replace('/root/.secrets/nexora-associacoes',str(sec))
   for cmd in ('id','tar','gpg','mongodump'):
    s=s.replace('/usr/bin/'+cmd,str(bins/cmd))
  elif n=='backup-caminhos-seguros.py':
   s=s.replace("root = abrir_diretorio_seguro('/var/backups/nexora-associacoes', modo_final=0o700)",f"root = abrir_diretorio_seguro('/out', uid=os.getuid(), gid=os.getgid(), modo_final=0o700, base_fd=os.open({str(base)!r}, os.O_RDONLY | os.O_DIRECTORY))")
  p=admin/n; p.write_text(s); p.chmod(0o600)
 _fixture.preparar_fixture(repo,base,admin,sec)
 def manifest():
  p=admin/'SHA256SUMS'; p.write_text(''.join(hashlib.sha256((admin/n).read_bytes()).hexdigest()+'  '+n+'\n' for n in names)); p.chmod(0o600)
 manifest()
 denied=subprocess.run(['/usr/bin/python3','-I',str(admin/'backup-admin-associacoes.py'),'mongo'],capture_output=True)
 check('MongoDB sem confirmação explícita é recusado',denied.returncode!=0)
 def run(typ,extra=None):
  env=os.environ.copy();env.update(extra or {})
  return subprocess.run(['/usr/bin/python3','-I',str(admin/'backup-admin-associacoes.py'),typ]+(['--writes-paused'] if typ=='mongo' else []),input=fpr+'\n',env=env,cwd='/tmp',capture_output=True,text=True,timeout=10)
 for typ,prefix in [('config','config-'),('mongo','mongo-')]:
  p=run(typ); dirs=list(out.glob(prefix+'*'))
  check(typ+' fluxo administrativo completo',p.returncode==0 and len(dirs)==1)
  d=dirs[0]; check(typ+' checksum',subprocess.run(['/usr/bin/sha256sum','-c','SHA256SUMS'],cwd=d,capture_output=True).returncode==0)
  check(typ+' manifesto externo pendente','estado_validacao=AGUARDANDO_VALIDACAO_EXTERNA' in (d/'MANIFESTO.txt').read_text())
  check(typ+' conteúdo fictício e permissões',next(d.glob('*.gpg')).stat().st_mode&0o777==0o600)
  e=json.loads((base/'ambiente.json').read_text());check(typ+' ambiente e cwd controlados',e['cwd']=='/' and e['env']['GNUPGHOME']=='/root/.gnupg' and e['env']['PATH']=='/usr/sbin:/usr/bin:/sbin:/bin')
 check('credencial temporária fictícia removida',not list(sec.glob('.dump-config-*')))
 before=set(out.iterdir()); common=admin/'backup-associacoes-common.sh';common.write_text(common.read_text()+'\n# alteração\n')
 for typ in ('config','mongo'):
  p=run(typ);check(typ+' recusa biblioteca alterada',p.returncode!=0 and set(out.iterdir())==before)
 manifest()
 (admin/'SHA256SUMS').write_text('0'*64+'  backup-admin-associacoes.py\n')
 p=run('config');check('manifesto incompleto recusado',p.returncode!=0 and set(out.iterdir())==before)
 manifest()
 spec=importlib.util.spec_from_file_location('admin_integrado',admin/'backup-admin-associacoes.py')
 module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
 acl=struct.pack('<I',2)+b''.join(struct.pack('<HHI',*entry) for entry in [(1,7,0xffffffff),(2,5,os.getuid()),(4,0,0xffffffff),(16,5,0xffffffff),(32,0,0xffffffff)])
 os.setxattr(admin,'system.posix_acl_access',acl)
 p=run('config');check('ACL administrativa incompatível recusada',p.returncode!=0)
 os.removexattr(admin,'system.posix_acl_access');admin.chmod(0o700)
 with patch.object(module.os,'getxattr',side_effect=OSError(errno.EACCES,'simulado')):
  try: module.validar_diretorios()
  except PermissionError: refused=True
  else: refused=False
 check('falha ao verificar ACL administrativa recusada',refused)
 admin_source=admin/'backup-admin-associacoes.py'; original=admin_source.read_text()
 admin_source.write_text(original.replace('st.st_uid != os.getuid()', 'st.st_uid != os.getuid()+1'))
 p=run('config');check('proprietário administrativo incorreto recusado',p.returncode!=0)
 admin_source.write_text(original);manifest()
 for var in ('PATH','BASH_ENV','ENV','PYTHONPATH','PYTHONHOME','GNUPGHOME','LD_PRELOAD','LD_LIBRARY_PATH'):
  value='/inexistente-injecao'
  # Caminho inexistente não injeta código; confirma apenas ambiente entregue ao filho.
  e=os.environ.copy();e[var]=value
  p=subprocess.run(['/usr/bin/python3','-I',str(admin/'backup-admin-associacoes.py'),'config'],input=fpr+'\n',env=e,cwd='/tmp',capture_output=True,text=True,timeout=10)
  result=json.loads((base/'ambiente.json').read_text()) if p.returncode==0 else {}
  check('ambiente inicial hostil '+var,p.returncode==0 and value not in result.get('env',{}).values() and result.get('cwd')=='/')
 print('Total:',count)
