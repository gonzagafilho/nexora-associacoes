#!/usr/bin/python3
import importlib.util
import errno
import struct
import socket
from unittest.mock import patch
import io
import os
import pathlib
import sys
import tarfile
import tempfile

repo=pathlib.Path(__file__).resolve().parents[1]
def preparar_fixture(repo, base, admin, sec):
    """Adapta somente identidades, caminhos e troca de privilégios para arquivos fictícios."""
    sec.mkdir(mode=0o700, exist_ok=True)
    sec.chmod(0o700)
    env_file=base/'fake.env'; env_file.write_bytes(b'CONFIG_FICTICIA=sim\n'); env_file.chmod(0o600)
    for name in ('admin.json','app.json','backup.json','mongod.conf','mongod.service'):
        path=sec/name
        if not path.exists():
            path.write_text('{"username":"nexora_associacoes_backup","password":"ficticia"}' if name=='backup.json' else 'conteudo-ficticio')
        path.chmod(0o600)
    s=(repo/'scripts/backup-origens-seguras.py').read_text()
    s=s.replace("BASE = '/root/nexora-backup-revisado'", 'BASE = '+repr(str(admin)))
    s=s.replace("ENV_PATH = '/home/servidor-dcnet/apps/associacao-bolepix/backend/.env'", "ENV_PATH = '/fake.env'")
    s=s.replace('/root/.secrets/nexora-associacoes', str(sec))
    s=s.replace('/etc/mongod-nexora-associacoes.conf', str(sec/'mongod.conf'))
    s=s.replace('/etc/systemd/system/mongod-nexora-associacoes.service', str(sec/'mongod.service'))
    s=s.replace("paths.abrir_diretorio_seguro(parent)", "paths.abrir_diretorio_seguro('/secrets', uid=os.getuid(), gid=os.getgid(), modo_final=0o700, base_fd=os.open("+repr(str(base))+",os.O_RDONLY|os.O_DIRECTORY))")
    s=s.replace("paths.abrir_diretorio_seguro('"+str(sec)+"')", "paths.abrir_diretorio_seguro('/secrets', uid=os.getuid(), gid=os.getgid(), modo_final=0o700, base_fd=os.open("+repr(str(base))+",os.O_RDONLY|os.O_DIRECTORY))")
    s=s.replace("paths.abrir_diretorio_seguro(prefix.rstrip('/'))", "paths.abrir_diretorio_seguro('/secrets', uid=os.getuid(), gid=os.getgid(), modo_final=0o700, base_fd=os.open("+repr(str(base))+",os.O_RDONLY|os.O_DIRECTORY))")
    s=s.replace('uid=0,modo=', 'uid=os.getuid(),modo=')
    s=s.replace('uid=0)', 'uid=os.getuid())').replace('st.st_uid!=0','st.st_uid!=os.getuid()').replace('st.st_gid!=0','st.st_gid!=os.getgid()').replace('st.st_gid != 0','st.st_gid != os.getgid()')
    s=s.replace("fd=os.open('/', os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)", "fd=os.open("+repr(str(base))+", os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)")
    # Somente setgroups e a correspondente conferência são simulados: o sandbox não permite setgroups.
    s=s.replace('os.setgroups([]); os.setgid(user.pw_gid); os.setuid(user.pw_uid)', 'os.setgid(user.pw_gid); os.setuid(user.pw_uid)')
    s=s.replace(' or os.getgroups():', ':')
    # Injeção de falha da origem e troca de nome para testes de falha e corrida.
    s=s.replace('def abrir_env_sem_privilegios():', "def abrir_env_sem_privilegios():\n    if os.environ.get('FAIL_SOURCE') == '1': raise RuntimeError('falha simulada')\n    if os.environ.get('SWAP_ROOT') == '1':\n        os.rename(os.environ['TEST_OUT'], os.environ['TEST_OUT']+'-movido'); os.mkdir(os.environ['TEST_OUT'],0o700)")
    p=admin/'backup-origens-seguras.py';p.write_text(s);p.chmod(0o600)
    return p


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as t:
     root=pathlib.Path(t); sec=root/'sec';sec.mkdir(mode=0o700)
     (root/'backup-caminhos-seguros.py').write_text((repo/'scripts/backup-caminhos-seguros.py').read_text())
     s=(repo/'scripts/backup-origens-seguras.py').read_text().replace("BASE = '/root/nexora-backup-revisado'",'BASE = '+repr(str(root)))
     s=s.replace("parentfd=paths.abrir_diretorio_seguro(parent)","parentfd=paths.abrir_diretorio_seguro('/sec', uid=os.getuid(), gid=os.getgid(), modo_final=0o700, base_fd=os.open("+repr(str(root))+", os.O_RDONLY|os.O_DIRECTORY))")
     s=s.replace('uid=0)', 'uid=os.getuid())').replace('st.st_gid != 0','st.st_gid != os.getgid()')
     modulepath=root/'origens.py';modulepath.write_text(s)
     spec=importlib.util.spec_from_file_location('origens',modulepath);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
     m.ADMIN_FILES=tuple(str(sec/('arquivo'+str(i))) for i in range(5));m.ENV_PATH=str(root/'.env')
     for p in m.ADMIN_FILES: pathlib.Path(p).write_bytes(b'ficticio');pathlib.Path(p).chmod(0o600)
     count=0
     def check(name,ok):
      global count
      count+=1;print(('OK ' if ok else 'FALHOU ')+name,flush=True)
      if not ok: raise SystemExit(1)
     def rejected(fn):
      try: fn()
      except (OSError,ValueError): return True
      return False
     data,_=m.abrir_administrativo(m.ADMIN_FILES[0]);check('leitura por descritor',data==b'ficticio')
     sec.rename(root/'sec-original'); sec.symlink_to(root/'sec-original',target_is_directory=True)
     check('link simbólico em ancestral da origem recusado',rejected(lambda:m.abrir_administrativo(m.ADMIN_FILES[0])))
     sec.unlink();(root/'sec-original').rename(sec)
     sock=socket.socket(socket.AF_UNIX)
     try:
      try: sock.bind(str(sec/'especial.socket'))
      except PermissionError: print('BLOQUEADO socket: sandbox não permite bind')
      else:
       dfd=os.open(sec,os.O_RDONLY|os.O_DIRECTORY)
       try: check('socket recusado',rejected(lambda:m.paths.abrir_arquivo_seguro(dfd,'especial.socket',uid=os.getuid())))
       finally: os.close(dfd);(sec/'especial.socket').unlink()
     finally: sock.close()
     alvo=pathlib.Path(m.ADMIN_FILES[0]);fd_mod=os.open(alvo,os.O_RDONLY);st_mod=os.fstat(fd_mod);original_read=os.read
     def mudar_apos_leitura(fd,n):
      data=original_read(fd,n)
      if data: alvo.write_bytes(b'alterado')
      return data
     try:
      with patch.object(m.os,'read',side_effect=mudar_apos_leitura):
       check('alteração durante leitura recusada',rejected(lambda:m.read_fd(fd_mod,st_mod)))
     finally: os.close(fd_mod);alvo.write_bytes(b'ficticio');alvo.chmod(0o600)

     fd=os.open(sec,os.O_RDONLY|os.O_DIRECTORY)
     try:
      check('proprietário incompatível',rejected(lambda:m.paths.abrir_arquivo_seguro(fd,'arquivo0',uid=os.getuid()+1)))
      f=m.paths.abrir_arquivo_seguro(fd,'arquivo0',uid=os.getuid(),modo=0o600)
      os.rename(sec/'arquivo0',sec/'original-aberto');(sec/'arquivo0').write_bytes(b'substituido');(sec/'arquivo0').chmod(0o600)
      check('substituição mantém descritor original',os.read(f,100)==b'ficticio');os.close(f)
      (sec/'arquivo0').unlink();os.rename(sec/'original-aberto',sec/'arquivo0')
     finally: os.close(fd)
     acl=struct.pack('<I',2)+b''.join(struct.pack('<HHI',*entry) for entry in [(1,6,0xffffffff),(2,4,os.getuid()),(4,0,0xffffffff),(16,4,0xffffffff),(32,0,0xffffffff)])
     os.setxattr(m.ADMIN_FILES[0],'system.posix_acl_access',acl)
     check('ACL de origem incompatível',rejected(lambda:m.abrir_administrativo(m.ADMIN_FILES[0])))
     os.removexattr(m.ADMIN_FILES[0],'system.posix_acl_access');pathlib.Path(m.ADMIN_FILES[0]).chmod(0o600)
     with patch.object(m.paths.os,'getxattr',side_effect=OSError(errno.EACCES,'simulado')):
      check('falha de verificação ACL',rejected(lambda:m.abrir_administrativo(m.ADMIN_FILES[0])))

     check('origem não autorizada',rejected(lambda:m.abrir_administrativo('/etc/passwd')))
     p=pathlib.Path(m.ADMIN_FILES[0]);p.unlink();p.symlink_to(m.ADMIN_FILES[1]);check('origem link simbólico',rejected(lambda:m.abrir_administrativo(str(p))))
     p.unlink();p.write_bytes(b'ficticio');p.chmod(0o600);os.link(p,sec/'extra');check('origem hardlink',rejected(lambda:m.abrir_administrativo(str(p))));(sec/'extra').unlink()
     p.chmod(0o666);check('origem gravável por terceiros',rejected(lambda:m.abrir_administrativo(str(p))));p.chmod(0o600)
     p.write_bytes(b'x'*(m.MAX_SIZE+1));check('tamanho excedido',rejected(lambda:m.abrir_administrativo(str(p))));p.write_bytes(b'ficticio')
     p.unlink();check('arquivo ausente',rejected(lambda:m.abrir_administrativo(str(p))));p.mkdir();check('diretório como arquivo',rejected(lambda:m.abrir_administrativo(str(p))));p.rmdir();os.mkfifo(p);check('FIFO recusado',rejected(lambda:m.abrir_administrativo(str(p))));p.unlink();p.write_bytes(b'ficticio');p.chmod(0o600)
     # A redução real de privilégios não é exercitável nesta conta; apenas o TAR é simulado.
     m.abrir_env_sem_privilegios=lambda:(b'env-ficticio',{'mode':0o640,'uid':os.getuid(),'gid':os.getgid(),'mtime_ns':1700000000000000000,'size':12})
     buffer=io.BytesIO(); saved=sys.stdout
     class Output:
      def __init__(self,b): self.buffer=b
     sys.stdout=Output(buffer)
     try:m.gerar_tar()
     finally:sys.stdout=saved
     buffer.seek(0)
     with tarfile.open(fileobj=buffer,mode='r:') as tar:
      names=tar.getnames()
      check('TAR simulado contém exatamente seis nomes',names==[m.ENV_PATH.lstrip('/')]+[p.lstrip('/') for p in m.ADMIN_FILES])
      info=tar.getmember(names[0]);check('metadados do env preservados',info.uid==os.getuid() and info.gid==os.getgid() and info.mode==0o640 and info.mtime==1700000000 and tar.extractfile(info).read()==b'env-ficticio')
     print('Total:',count)
