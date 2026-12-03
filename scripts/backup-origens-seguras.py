#!/usr/bin/python3
"""Leitura de origens autorizadas para backup, sem arquivos TAR temporários."""
import ctypes
import io
import json
import os
import pwd
import stat
import struct
import sys
import tarfile
import urllib.parse
import importlib.util

BASE = '/root/nexora-backup-revisado'
ENV_PATH = '/home/servidor-dcnet/apps/associacao-bolepix/backend/.env'
ADMIN_FILES = (
    '/root/.secrets/nexora-associacoes/admin.json',
    '/root/.secrets/nexora-associacoes/app.json',
    '/root/.secrets/nexora-associacoes/backup.json',
    '/etc/mongod-nexora-associacoes.conf',
    '/etc/systemd/system/mongod-nexora-associacoes.service',
)
MAX_SIZE = 1024 * 1024
spec = importlib.util.spec_from_file_location('caminhos_seguros', BASE + '/backup-caminhos-seguros.py')
paths = importlib.util.module_from_spec(spec)
spec.loader.exec_module(paths)


def read_fd(fd, st):
    if st.st_size > MAX_SIZE:
        raise ValueError('Origem excede tamanho permitido')
    chunks=[]; total=0
    while True:
        part=os.read(fd, min(65536, MAX_SIZE+1-total))
        if not part: break
        chunks.append(part); total += len(part)
        if total > MAX_SIZE: raise ValueError('Origem excede tamanho permitido')
    end=os.fstat(fd)
    if (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns) != (end.st_dev, end.st_ino, end.st_size, end.st_mtime_ns, end.st_ctime_ns) or total != st.st_size:
        raise ValueError('Origem modificada durante leitura')
    return b''.join(chunks)


def abrir_administrativo(path):
    if path not in ADMIN_FILES:
        raise ValueError('Origem não autorizada')
    parent, name = os.path.split(path)
    parentfd=paths.abrir_diretorio_seguro(parent)
    try:
        fd=paths.abrir_arquivo_seguro(parentfd, name, uid=0)
        try:
            st=os.fstat(fd)
            if st.st_gid != 0: raise PermissionError('Grupo de origem inválido')
            paths.verificar_acl(fd)
            if path.startswith('/root/.secrets/') and stat.S_IMODE(st.st_mode) != 0o600:
                raise PermissionError('Modo de segredo inválido')
            return read_fd(fd, st), st
        finally: os.close(fd)
    finally: os.close(parentfd)


def fechar_descritores(writer):
    for entry in os.listdir('/proc/self/fd'):
        fd_num=int(entry)
        if fd_num > 2 and fd_num != writer:
            try: os.close(fd_num)
            except OSError: pass


def reduzir_privilegios(user):
    libc=ctypes.CDLL(None, use_errno=True)
    if libc.prctl(38, 1, 0, 0, 0) != 0: raise PermissionError('Não foi possível restringir privilégios')
    os.setgroups([]); os.setgid(user.pw_gid); os.setuid(user.pw_uid)
    if os.getresuid() != (user.pw_uid,)*3 or os.getresgid() != (user.pw_gid,)*3 or os.getgroups():
        raise PermissionError('Privilégios residuais')
    with open('/proc/self/status', encoding='ascii') as status_file:
        capabilities={line.split(':',1)[0]:line.split(':',1)[1].strip() for line in status_file if line.startswith(('CapInh:', 'CapPrm:', 'CapEff:', 'CapAmb:'))}
    if set(capabilities) != {'CapInh','CapPrm','CapEff','CapAmb'} or any(int(v,16) for v in capabilities.values()):
        raise PermissionError('Capacidades residuais')


def ler_env_autorizado(dir_fd, nome, uid, gid):
    f=paths.abrir_arquivo_seguro(dir_fd,nome,uid=uid)
    try:
        st=os.fstat(f)
        if st.st_gid != gid: raise PermissionError('Grupo do arquivo inválido')
        paths.verificar_acl(f)
        return read_fd(f,st),st
    finally: os.close(f)


def abrir_env_sem_privilegios():
    user=pwd.getpwnam('servidor-dcnet')
    if user.pw_uid == 0 or user.pw_gid == 0: raise PermissionError('Identidade não autorizada')
    reader, writer=os.pipe()
    pid=os.fork()
    if pid == 0:
        try:
            os.close(reader)
            fechar_descritores(writer)
            reduzir_privilegios(user)
            fd=os.open('/', os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
            try:
                pieces=ENV_PATH.strip('/').split('/')
                for part in pieces[:-1]:
                    nxt=os.open(part,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=fd)
                    os.close(fd); fd=nxt
                    st_dir=os.fstat(fd)
                    if st_dir.st_uid not in (0,user.pw_uid) or st_dir.st_mode & 0o002 or (st_dir.st_uid == 0 and st_dir.st_mode & 0o020):
                        raise PermissionError('Diretório da configuração inseguro')
                    paths.verificar_acl(fd)
                data,st=ler_env_autorizado(fd,pieces[-1],user.pw_uid,user.pw_gid)
                meta={'uid':st.st_uid,'gid':st.st_gid,'mode':stat.S_IMODE(st.st_mode),'mtime_ns':st.st_mtime_ns,'size':len(data)}
                header=json.dumps(meta,separators=(',',':')).encode('ascii')
                if len(header)>1024: raise ValueError('Metadados excedem limite')
                with os.fdopen(writer,'wb') as w: w.write(struct.pack('!I',len(header))+header+data)
            finally: os.close(fd)
            os._exit(0)
        except BaseException:
            os._exit(1)
    os.close(writer)
    try:
        with os.fdopen(reader,'rb') as r: packet=r.read(MAX_SIZE+1029)
        _, status=os.waitpid(pid,0)
        if not os.WIFEXITED(status) or os.WEXITSTATUS(status)!=0 or len(packet)<4:
            raise RuntimeError('Falha na leitura não privilegiada da configuração')
        size=struct.unpack('!I',packet[:4])[0]
        if size>1024 or len(packet)<4+size: raise ValueError('Cabeçalho inválido')
        meta=json.loads(packet[4:4+size]); data=packet[4+size:]
        if set(meta) != {'uid','gid','mode','mtime_ns','size'} or any(type(v) is not int for v in meta.values()): raise ValueError('Metadados inválidos')
        if meta['uid']!=user.pw_uid or meta['gid']!=user.pw_gid or not 0<=meta['mode']<=0o777 or meta['mode'] & 0o022 or not 0<=meta['mtime_ns']<2**63 or meta['size']!=len(data) or len(data)>MAX_SIZE:
            raise ValueError('Metadados não autorizados')
        return data,meta
    finally:
        pass


def gerar_tar():
    env,metadata=abrir_env_sem_privilegios()
    with tarfile.open(fileobj=sys.stdout.buffer,mode='w|') as tar:
        info=tarfile.TarInfo(ENV_PATH.lstrip('/')); info.size=len(env); info.mode=metadata['mode']; info.uid=metadata['uid']; info.gid=metadata['gid']; info.mtime=metadata['mtime_ns']/1000000000
        tar.addfile(info,io.BytesIO(env))
        for path in ADMIN_FILES:
            data,st=abrir_administrativo(path)
            info=tarfile.TarInfo(path.lstrip('/')); info.size=len(data); info.mode=stat.S_IMODE(st.st_mode); info.uid=st.st_uid; info.gid=st.st_gid; info.mtime=int(st.st_mtime)
            tar.addfile(info,io.BytesIO(data))


def configurar_mongo(dest):
    if not dest.startswith('/root/.secrets/nexora-associacoes/.dump-config-') or '/' in dest[len('/root/.secrets/nexora-associacoes/'):]:
        raise ValueError('Destino temporário inválido')
    data,_=abrir_administrativo('/root/.secrets/nexora-associacoes/backup.json')
    v=json.loads(data)
    if v.get('username')!='nexora_associacoes_backup' or not isinstance(v.get('password'),str) or not v['password']:
        raise ValueError('Credencial inválida')
    parent=paths.abrir_diretorio_seguro('/root/.secrets/nexora-associacoes')
    try:
        fd=os.open(os.path.basename(dest),os.O_WRONLY|os.O_NOFOLLOW|os.O_CLOEXEC,dir_fd=parent)
        try:
            st=os.fstat(fd)
            if not stat.S_ISREG(st.st_mode) or st.st_uid!=0 or st.st_gid!=0 or st.st_nlink!=1 or stat.S_IMODE(st.st_mode)!=0o600:
                raise PermissionError('Arquivo temporário inválido')
            paths.verificar_acl(fd)
            uri='mongodb://nexora_associacoes_backup@127.0.0.1:27018/nexora_associacoes?authSource=nexora_associacoes&directConnection=true'
            content='uri: '+json.dumps(uri)+'\npassword: '+json.dumps(v['password'])+'\n'
            with os.fdopen(fd,'w',encoding='utf8',closefd=False) as f: f.write(content)
        finally: os.close(fd)
    finally: os.close(parent)


def validar_config(dest):
    prefix='/root/.secrets/nexora-associacoes/'
    if not dest.startswith(prefix+'.dump-config-') or '/' in dest[len(prefix):]: raise ValueError('Configuração não autorizada')
    secret,_=abrir_administrativo(prefix+'backup.json')
    values=json.loads(secret)
    if values.get('username')!='nexora_associacoes_backup' or not isinstance(values.get('password'),str) or not values['password']: raise ValueError('Credencial inválida')
    directory=paths.abrir_diretorio_seguro(prefix.rstrip('/'))
    try:
        f=paths.abrir_arquivo_seguro(directory,os.path.basename(dest),uid=0,modo=0o600)
        try:
            st=os.fstat(f)
            if st.st_gid!=0: raise PermissionError('Grupo inválido')
            paths.verificar_acl(f)
            data=read_fd(f,st)
        finally: os.close(f)
    finally: os.close(directory)
    uri='mongodb://nexora_associacoes_backup@127.0.0.1:27018/nexora_associacoes?authSource=nexora_associacoes&directConnection=true'
    expected=('uri: '+json.dumps(uri)+'\npassword: '+json.dumps(values['password'])+'\n').encode()
    if data != expected: raise ValueError('Configuração temporária inválida')


if __name__ == '__main__':
    try:
        if sys.argv[1:] == ['tar']: gerar_tar()
        elif sys.argv[1:] == ['validar-diretorio']:
            directory=paths.abrir_diretorio_seguro('/root/.secrets/nexora-associacoes'); os.close(directory)
        elif len(sys.argv)==3 and sys.argv[1]=='validar-config': validar_config(sys.argv[2])
        elif len(sys.argv)==3 and sys.argv[1]=='mongo-config': configurar_mongo(sys.argv[2])
        else: raise ValueError('Operação não autorizada')
    except (OSError,ValueError,RuntimeError,KeyError):
        print('Falha segura ao ler origens autorizadas.',file=sys.stderr)
        raise SystemExit(1)
