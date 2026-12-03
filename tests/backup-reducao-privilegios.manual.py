#!/usr/bin/python3
"""PENDENTE_DE_VALIDACAO_PRIVILEGIADA: execução futura somente como root.

Utiliza apenas arquivos fictícios próprios; não abre origens de produção.
Executar com Python isolado a partir da cópia administrativa revisada.
"""
import importlib.util
import os
import pwd
import subprocess
import sys
import tempfile

if os.geteuid() != 0:
    raise SystemExit('Requer root; teste não executado.')
user = pwd.getpwnam('servidor-dcnet')
if user.pw_uid == 0 or user.pw_gid == 0:
    raise SystemExit('Identidade de teste inválida.')
if os.path.realpath(__file__) != '/root/nexora-backup-revisado/backup-reducao-privilegios.manual.py' or os.path.islink(__file__):
    raise SystemExit('Execute somente a cópia administrativa protegida.')
result = subprocess.run(['/usr/bin/python3', '-I', '/root/nexora-backup-revisado/backup-admin-associacoes.py', '--verificar'], env={'PATH':'/usr/sbin:/usr/bin:/sbin:/bin','HOME':'/root','LANG':'C','LC_ALL':'C'}, cwd='/', check=False)
if result.returncode:
    raise SystemExit('Manifesto administrativo não validado.')
module_path = '/root/nexora-backup-revisado/backup-origens-seguras.py'
spec = importlib.util.spec_from_file_location('origens_revisadas', module_path)
origens = importlib.util.module_from_spec(spec)
spec.loader.exec_module(origens)

with tempfile.TemporaryDirectory(prefix='nexora-privilegios-ficticios-') as directory:
    os.chmod(directory, 0o755)
    allowed = os.path.join(directory, 'permitido.txt')
    restricted = os.path.join(directory, 'restrito.txt')
    for path in (allowed, restricted):
        with open(path, 'wb') as stream:
            stream.write(b'dados-ficticios')
        os.chmod(path, 0o600)
    os.chown(allowed, user.pw_uid, user.pw_gid)
    privileged_fd = os.open(restricted, os.O_RDONLY | os.O_CLOEXEC)

    def child(simulate_failure):
        read_fd, write_fd = os.pipe()
        pid = os.fork()
        if pid == 0:
            os.close(read_fd)
            try:
                origens.fechar_descritores(write_fd)
                try:
                    os.fstat(privileged_fd)
                except OSError:
                    pass
                else:
                    raise AssertionError('Descritor privilegiado herdado')
                if simulate_failure:
                    def deny(_):
                        raise PermissionError('falha simulada')
                    os.setgroups = deny
                    try:
                        origens.reduzir_privilegios(user)
                    except PermissionError:
                        os.write(write_fd, b'falha-segura')
                        os._exit(0)
                    raise AssertionError('Falha não foi detectada')
                origens.reduzir_privilegios(user)
                assert os.getresuid() == (user.pw_uid,) * 3
                assert os.getresgid() == (user.pw_gid,) * 3
                assert os.getgroups() == []
                with open('/proc/self/status', encoding='ascii') as status:
                    lines = list(status)
                    assert any(line.strip() == 'NoNewPrivs:\t1' for line in lines)
                    caps = {line.split(':', 1)[0]: line.split(':', 1)[1].strip()
                            for line in lines if line.startswith(('CapInh:', 'CapPrm:', 'CapEff:', 'CapAmb:'))}
                assert set(caps) == {'CapInh', 'CapPrm', 'CapEff', 'CapAmb'}
                assert all(int(value, 16) == 0 for value in caps.values())
                try:
                    os.setuid(0)
                except PermissionError:
                    pass
                else:
                    raise AssertionError('Recuperou root')
                directory_fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
                try:
                    data, _ = origens.ler_env_autorizado(directory_fd, 'permitido.txt', user.pw_uid, user.pw_gid)
                    assert data == b'dados-ficticios'
                finally:
                    os.close(directory_fd)
                try:
                    with open(restricted, 'rb'):
                        raise AssertionError('Leu arquivo exclusivo de root')
                except PermissionError:
                    pass
                os.write(write_fd, b'validado')
                os._exit(0)
            except BaseException:
                os._exit(1)
        os.close(write_fd)
        with os.fdopen(read_fd, 'rb') as stream:
            result = stream.read()
        _, status = os.waitpid(pid, 0)
        if not os.WIFEXITED(status) or os.WEXITSTATUS(status) != 0:
            raise SystemExit('Teste privilegiado falhou.')
        return result

    try:
        if child(False) != b'validado' or child(True) != b'falha-segura':
            raise SystemExit('Resultado inesperado.')
    finally:
        os.close(privileged_fd)
print('Redução de privilégios validada com arquivos fictícios.')
