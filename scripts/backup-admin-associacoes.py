#!/usr/bin/python3
"""Ponto de entrada administrativo para cópias protegidas revisadas."""
import errno
import hashlib
import os
import stat
import sys

ADMIN = '/root/nexora-backup-revisado'
ARQUIVOS = ('backup-admin-associacoes.py', 'backup-associacoes-common.sh',
            'backup-config-associacoes.sh', 'backup-mongo-associacoes.sh',
            'backup-caminhos-seguros.py', 'backup-origens-seguras.py',
            'backup-reducao-privilegios.manual.py')


def validar_diretorios():
    fd = os.open('/', os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for component in ('', 'root', 'nexora-backup-revisado'):
            if component:
                nxt = os.open(component, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
                os.close(fd)
                fd = nxt
            st = os.fstat(fd)
            if st.st_uid != 0 or st.st_gid != 0 or st.st_mode & 0o022:
                raise PermissionError('Diretório administrativo inseguro')
            if component == 'nexora-backup-revisado' and stat.S_IMODE(st.st_mode) != 0o700:
                raise PermissionError('Modo do diretório administrativo inválido')
            for acl in ('system.posix_acl_access', 'system.posix_acl_default'):
                try:
                    os.getxattr(fd, acl)
                except OSError as exc:
                    if exc.errno != errno.ENODATA:
                        raise PermissionError('Não foi possível verificar ACL') from exc
                else:
                    raise PermissionError('ACL administrativa não permitida')
        return fd
    except BaseException:
        os.close(fd)
        raise


def ler_regular(fd, name):
    f = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
    try:
        st = os.fstat(f)
        if not stat.S_ISREG(st.st_mode) or st.st_uid != 0 or st.st_gid != 0 or st.st_nlink != 1 or stat.S_IMODE(st.st_mode) != 0o600:
            raise PermissionError('Arquivo administrativo inseguro')
        try:
            os.getxattr(f, 'system.posix_acl_access')
        except OSError as exc:
            if exc.errno != errno.ENODATA:
                raise PermissionError('Não foi possível verificar ACL do arquivo') from exc
        else:
            raise PermissionError('ACL de arquivo não permitida')
        with os.fdopen(f, 'rb', closefd=False) as stream:
            return stream.read()
    finally:
        os.close(f)


def verificar(fd):
    manifest = ler_regular(fd, 'SHA256SUMS').decode('ascii').splitlines()
    expected = {}
    for line in manifest:
        checksum, sep, name = line.partition('  ')
        if not sep or name not in ARQUIVOS or name in expected or len(checksum) != 64 or any(c not in '0123456789abcdef' for c in checksum):
            raise ValueError('Manifesto administrativo inválido')
        expected[name] = checksum
    if set(expected) != set(ARQUIVOS):
        raise ValueError('Manifesto administrativo incompleto')
    for name in ARQUIVOS:
        if hashlib.sha256(ler_regular(fd, name)).hexdigest() != expected[name]:
            raise ValueError('Integridade administrativa divergente')


def main():
    if sys.argv[1:] not in (['config'], ['mongo', '--writes-paused'], ['--verificar'], ['--teste-privilegios']):
        raise ValueError('Uso: config | mongo --writes-paused | --verificar | --teste-privilegios')
    if os.geteuid() != 0:
        raise PermissionError('Requer root')
    fd = validar_diretorios()
    try:
        verificar(fd)
        if sys.argv[1] == '--verificar':
            return
        if sys.argv[1] == '--teste-privilegios':
            os.chdir('/')
            os.execve('/usr/bin/python3', ['/usr/bin/python3', '-I', ADMIN + '/backup-reducao-privilegios.manual.py'], {'PATH':'/usr/sbin:/usr/bin:/sbin:/bin','HOME':'/root','LANG':'C','LC_ALL':'C'})
        script, arg = ('backup-config-associacoes.sh', '--confirmar-backup') if sys.argv[1] == 'config' else ('backup-mongo-associacoes.sh', '--writes-paused')
        env = {'PATH': '/usr/sbin:/usr/bin:/sbin:/bin', 'HOME': '/root', 'GNUPGHOME': '/root/.gnupg', 'LANG': 'C', 'LC_ALL': 'C', 'NEXORA_ADMIN_AUTORIZADO': '1'}
        os.chdir('/')
        os.execve('/bin/bash', ['/bin/bash', ADMIN + '/' + script, arg], env)
    finally:
        os.close(fd)


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, UnicodeError) as exc:
        print('Execução administrativa recusada: ' + str(exc), file=sys.stderr)
        raise SystemExit(1)
