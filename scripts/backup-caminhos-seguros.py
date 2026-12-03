#!/usr/bin/python3
"""Primitivas de abertura por descritores para futura integração dos backups."""
import errno
import os
import stat


def verificar_acl(fd):
    # Qualquer ACL POSIX estendida ou padrão é recusada; falhas de leitura
    # diferentes de ausência não podem ser confundidas com ausência de ACL.
    for name in ('system.posix_acl_access', 'system.posix_acl_default'):
        try:
            os.getxattr(fd, name)
        except OSError as exc:
            if exc.errno != errno.ENODATA:
                raise PermissionError('Não foi possível verificar ACL') from exc
        else:
            raise PermissionError('ACL não permitida em caminho protegido')


def abrir_diretorio_seguro(path, uid=0, gid=0, modo_final=None, *, base_fd=None):
    """Abre cada componente sem seguir links, conferindo dono e escrita.

    Os descritores mantêm as verificações ligadas aos diretórios abertos.
    ACLs são recusadas integralmente, inclusive ACLs padrão.
    """
    if not path.startswith('/') or any(x in ('.', '..') for x in path.split('/')):
        raise ValueError('Caminho absoluto inválido')
    fd = os.dup(base_fd) if base_fd is not None else os.open('/', os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        parts = [x for x in path.split('/') if x]
        for idx, name in enumerate([''] + parts):
            if name:
                next_fd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=fd)
                os.close(fd)
                fd = next_fd
            st = os.fstat(fd)
            if st.st_uid != uid or st.st_gid != gid or st.st_mode & 0o022:
                raise PermissionError('Diretório com proprietário ou permissões incompatíveis')
            verificar_acl(fd)
            if idx == len(parts) and modo_final is not None and stat.S_IMODE(st.st_mode) != modo_final:
                raise PermissionError('Modo do diretório final incompatível')
        return fd
    except BaseException:
        os.close(fd)
        raise


def abrir_arquivo_seguro(dir_fd, nome, uid=0, modo=None):
    if not nome or '/' in nome or nome in ('.', '..'):
        raise ValueError('Nome de arquivo inválido')
    fd = os.open(nome, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=dir_fd)
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_uid != uid or st.st_nlink != 1:
            raise PermissionError('Arquivo não autorizado')
        if st.st_mode & 0o022 or (modo is not None and stat.S_IMODE(st.st_mode) != modo):
            raise PermissionError('Permissões de arquivo incompatíveis')
        return fd
    except BaseException:
        os.close(fd)
        raise


def publicar_sem_sobrescrever(dir_fd, origem, destino):
    """Publica no mesmo diretório, atomicamente, sem substituir destino."""
    import ctypes
    if any(not n or '/' in n or n in ('.', '..') for n in (origem, destino)):
        raise ValueError('Nome de publicação inválido')
    libc = ctypes.CDLL(None, use_errno=True)
    renameat2 = libc.renameat2
    renameat2.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint)
    renameat2.restype = ctypes.c_int
    if renameat2(dir_fd, os.fsencode(origem), dir_fd, os.fsencode(destino), 1) != 0:
        code = ctypes.get_errno()
        raise OSError(code, os.strerror(code))


class FalhaSincronizacaoAposPublicacao(RuntimeError):
    pass


def armazenar(tipo, comando):
    """Gera e publica um conjunto usando exclusivamente descritores abertos."""
    import datetime
    import secrets
    import subprocess
    import signal
    import sys
    if tipo not in ('config', 'mongo') or not comando:
        raise ValueError('Tipo ou produtor inválido')
    def interromper(signum, frame):
        raise InterruptedError('Backup interrompido')
    signal.signal(signal.SIGTERM, interromper)
    signal.signal(signal.SIGINT, interromper)
    root = abrir_diretorio_seguro('/var/backups/nexora-associacoes', modo_final=0o700)
    nome = None
    criado = False
    work = None
    try:
        data = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
        nome = '.' + tipo + '-' + data + '-' + secrets.token_hex(8)
        final = nome[1:]
        os.mkdir(nome, 0o700, dir_fd=root)
        criado = True
        work = os.open(nome, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=root)
        arquivo = 'configuracoes.tar.gpg' if tipo == 'config' else 'nexora-associacoes.archive.gz.gpg'
        out = os.open(arquivo, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600, dir_fd=work)
        with os.fdopen(out, 'wb') as f:
            result = subprocess.run(comando, stdout=f, check=False)
            f.flush()
            os.fsync(f.fileno())
        if result.returncode != 0:
            raise RuntimeError('Falha ao gerar o backup cifrado')
        if os.stat(arquivo, dir_fd=work, follow_symlinks=False).st_size == 0:
            raise RuntimeError('Arquivo cifrado vazio')
        # cwd é ancorado ao descritor, não ao nome do diretório temporário.
        import hashlib
        fd = abrir_arquivo_seguro(work, arquivo, uid=os.geteuid(), modo=0o600)
        try:
            with os.fdopen(fd, 'rb') as f:
                digest = hashlib.file_digest(f, 'sha256').hexdigest()
        except BaseException:
            raise
        def escrever(name, data):
            fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600, dir_fd=work)
            with os.fdopen(fd, 'w', encoding='ascii') as f:
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
        escrever('SHA256SUMS', digest + '  ' + arquivo + '\n')
        # Releitura independente dos bytes cifrados antes da publicação.
        fd = abrir_arquivo_seguro(work, arquivo, uid=os.geteuid(), modo=0o600)
        with os.fdopen(fd, 'rb') as f:
            if hashlib.file_digest(f, 'sha256').hexdigest() != digest:
                raise RuntimeError('Checksum divergente')
        size = os.stat(arquivo, dir_fd=work, follow_symlinks=False).st_size
        escrever('MANIFESTO.txt', 'tipo=%s\ndata_utc=%s\ntamanho_bytes=%s\nfingerprint=D68A2BC319C27B359BA0ACD409B2CD3733A8D512\nsha256=%s\nestado_validacao=AGUARDANDO_VALIDACAO_EXTERNA\n' % ('configuracoes' if tipo == 'config' else 'mongodb', data, size, digest))
        os.fsync(work)
        publicar_sem_sobrescrever(root, nome, final)
        nome = None
        try:
            os.fsync(root)
        except OSError as exc:
            raise FalhaSincronizacaoAposPublicacao('Backup publicado, mas sincronização do diretório falhou; persistência não confirmada: '+final) from exc
        print('Backup cifrado publicado: /var/backups/nexora-associacoes/' + final)
        print('Estado: AGUARDANDO_VALIDACAO_EXTERNA')
    finally:
        if work is not None:
            if nome is not None:
                for filename in os.listdir(work):
                    os.unlink(filename, dir_fd=work)
            os.close(work)
        if nome is not None and criado:
            os.rmdir(nome, dir_fd=root)
        os.close(root)


if __name__ == '__main__':
    import sys
    if len(sys.argv) < 4 or sys.argv[2] != '--':
        raise SystemExit('Uso interno: armazenamento tipo -- produtor [argumentos]')
    try:
        armazenar(sys.argv[1], sys.argv[3:])
    except FalhaSincronizacaoAposPublicacao as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(1)
    except (OSError, ValueError, RuntimeError) as exc:
        print('Backup não publicado: ' + str(exc), file=sys.stderr)
        raise SystemExit(1)
