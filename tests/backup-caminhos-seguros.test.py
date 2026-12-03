#!/usr/bin/python3
import importlib.util
import os
from pathlib import Path
import tempfile
import errno
import struct
from unittest.mock import patch

path = Path(__file__).resolve().parents[1] / 'scripts/backup-caminhos-seguros.py'
spec = importlib.util.spec_from_file_location('backup_caminhos', path)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
count = 0

def check(name, fun):
    global count
    fun()
    count += 1
    print('OK', name)

def reject(fn):
    try:
        fn()
    except (OSError, ValueError):
        return
    raise AssertionError('operação indevidamente aceita')

with tempfile.TemporaryDirectory() as d:
    root = Path(d)
    (root/'arquivo').write_text('ficticio')
    (root/'arquivo').chmod(0o600)
    fd = os.open(d, os.O_RDONLY | os.O_DIRECTORY)
    try:
        (root/'seguro').mkdir(mode=0o700)
        (root/'seguro'/'destino').mkdir(mode=0o700)
        def abrir(path='/seguro/destino', uid=os.getuid(), gid=os.getgid()):
            return m.abrir_diretorio_seguro(path, uid=uid, gid=gid, modo_final=0o700, base_fd=fd)
        def abrir_fechar():
            os.close(abrir())
        check('destino autorizado e ancestrais seguros', abrir_fechar)
        check('diretório com proprietário diferente recusado', lambda: reject(lambda: abrir(uid=os.getuid()+1)))
        (root/'seguro').chmod(0o777)
        check('ancestral gravável recusado', lambda: reject(abrir))
        (root/'seguro').chmod(0o700)
        (root/'seguro'/'destino').chmod(0o750)
        check('modo do destino incompatível recusado', lambda: reject(abrir))
        (root/'seguro'/'destino').chmod(0o700)
        (root/'alias').symlink_to('seguro', target_is_directory=True)
        check('link simbólico ancestral recusado', lambda: reject(lambda: abrir('/alias/destino')))
        # ACL POSIX real: user_obj rwx, named user r-x, group_obj ---, mask r-x, other ---.
        acl = struct.pack('<I', 2) + b''.join(struct.pack('<HHI', *e) for e in [(1,7,0xffffffff),(2,5,os.getuid()),(4,0,0xffffffff),(16,5,0xffffffff),(32,0,0xffffffff)])
        os.setxattr(root/'seguro'/'destino', 'system.posix_acl_access', acl)
        check('ACL presente recusada', lambda: reject(abrir))
        os.removexattr(root/'seguro'/'destino', 'system.posix_acl_access')
        def acl_indisponivel():
            with patch.object(m.os, 'getxattr', side_effect=OSError(errno.EACCES, 'negado')):
                reject(abrir)
        check('impossibilidade de verificar ACL recusada', acl_indisponivel)
        def valid():
            f = m.abrir_arquivo_seguro(fd, 'arquivo', os.getuid(), 0o600)
            try: assert os.read(f, 100) == b'ficticio'
            finally: os.close(f)
        check('arquivo regular autorizado', valid)
        check('nome com caminho recusado', lambda: reject(lambda: m.abrir_arquivo_seguro(fd, '../arquivo', os.getuid())))
        (root/'link').symlink_to('arquivo')
        check('link simbólico recusado', lambda: reject(lambda: m.abrir_arquivo_seguro(fd, 'link', os.getuid())))
        check('proprietário incorreto recusado', lambda: reject(lambda: m.abrir_arquivo_seguro(fd, 'arquivo', os.getuid()+1)))
        (root/'arquivo').chmod(0o622)
        check('arquivo gravável por terceiros recusado', lambda: reject(lambda: m.abrir_arquivo_seguro(fd, 'arquivo', os.getuid())))
        (root/'arquivo').chmod(0o600)
        os.link(root/'arquivo', root/'hardlink')
        check('hardlink recusado', lambda: reject(lambda: m.abrir_arquivo_seguro(fd, 'arquivo', os.getuid())))
        (root/'hardlink').unlink()
        opened = m.abrir_arquivo_seguro(fd, 'arquivo', os.getuid(), 0o600)
        (root/'arquivo').rename(root/'original')
        (root/'arquivo').write_text('substituido')
        check('descritor preserva arquivo aberto após substituição', lambda: (os.read(opened, 100) == b'ficticio') or (_ for _ in ()).throw(AssertionError()))
        os.close(opened)
        check('diretório de origem recusado como arquivo', lambda: reject(lambda: m.abrir_arquivo_seguro(fd, '.', os.getuid())))
        (root/'parcial').mkdir()
        check('publicação atômica em diretório aberto', lambda: m.publicar_sem_sobrescrever(fd, 'parcial', 'concluido'))
        (root/'segundo').mkdir()
        check('destino existente não sobrescrito', lambda: reject(lambda: m.publicar_sem_sobrescrever(fd, 'segundo', 'concluido')))
        def executar_fsync(falhar_em):
            real_fsync=os.fsync; calls=[]
            def simular_fsync(f):
                calls.append(f)
                if len(calls)==falhar_em: raise OSError('falha fsync simulada')
                return real_fsync(f)
            before=set(os.listdir(fd))
            with patch.object(m,'abrir_diretorio_seguro',side_effect=lambda *a,**k: os.dup(fd)), patch.object(m.os,'fsync',side_effect=simular_fsync):
                try: m.armazenar('config',['/usr/bin/printf','cifra-ficticia'])
                except OSError:
                    assert falhar_em==1 and set(os.listdir(fd))==before
                except RuntimeError as e:
                    assert falhar_em==5 and 'Backup publicado' in str(e) and len(set(os.listdir(fd))-before)==1
                else:
                    assert falhar_em==0 and len(calls)==5
        check('fsync em arquivos e diretórios',lambda: executar_fsync(0))
        check('falha fsync anterior à publicação',lambda: executar_fsync(1))
        check('falha fsync posterior à publicação identificada',lambda: executar_fsync(5))
        assert (root/'segundo').is_dir() and (root/'concluido').is_dir()
    finally:
        os.close(fd)
print('Total:', count)
