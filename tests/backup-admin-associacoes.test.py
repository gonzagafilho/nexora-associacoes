#!/usr/bin/python3
"""Testes de manifesto usando apenas arquivos e diretórios fictícios."""
import hashlib
import importlib.util
import os
import pathlib
import tempfile

repo = pathlib.Path(__file__).resolve().parents[1]
source = (repo/'scripts/backup-admin-associacoes.py').read_text()
# A cópia de teste usa o proprietário da sessão para arquivos fictícios;
# não altera a verificação da instalação de produção.
source = source.replace('st.st_uid != 0 or st.st_gid != 0', 'st.st_uid != os.getuid() or st.st_gid != os.getgid()')
with tempfile.TemporaryDirectory() as temp:
    root = pathlib.Path(temp)
    modpath = root/'admin_test.py'
    modpath.write_text(source)
    spec = importlib.util.spec_from_file_location('admin_test', modpath)
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    for name in mod.ARQUIVOS:
        p=root/name; p.write_text('conteudo simulado '+name); p.chmod(0o600)
    def manifest():
        p=root/'SHA256SUMS'
        p.write_text(''.join(hashlib.sha256((root/n).read_bytes()).hexdigest()+'  '+n+'\n' for n in mod.ARQUIVOS)); p.chmod(0o600)
    manifest(); fd=os.open(root,os.O_RDONLY|os.O_DIRECTORY)
    def reject(fn):
        try: fn()
        except (OSError,ValueError): return
        raise AssertionError('operação aceita')
    try:
        mod.verificar(fd); print('OK manifesto e arquivos simulados')
        p=root/mod.ARQUIVOS[1]; p.write_text('substituido')
        reject(lambda: mod.verificar(fd)); print('OK alteração de arquivo recusada')
        manifest(); p.chmod(0o666)
        reject(lambda: mod.verificar(fd)); print('OK permissão excessiva recusada')
        p.chmod(0o600); p.unlink(); p.symlink_to(mod.ARQUIVOS[2])
        reject(lambda: mod.verificar(fd)); print('OK link simbólico recusado')
        p.unlink(); p.write_text('ficticio'); p.chmod(0o600); manifest()
        (root/'SHA256SUMS').write_text('0'*64+'  externo.py\n')
        reject(lambda: mod.verificar(fd)); print('OK biblioteca externa recusada')
    finally:
        os.close(fd)
print('Total: 5')

# Uma cópia fictícia do ponto de entrada executa scripts inofensivos e expõe
# somente o ambiente recebido por eles; não contém comandos de backup.
import json
import subprocess
with tempfile.TemporaryDirectory() as temp:
    root=pathlib.Path(temp); root.chmod(0o700)
    src=(repo/'scripts/backup-admin-associacoes.py').read_text()
    src=src.replace("ADMIN = '/root/nexora-backup-revisado'", 'ADMIN = '+repr(str(root)))
    src=src.replace("os.open('/', os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)", 'os.open('+repr(str(root))+', os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)')
    src=src.replace("for component in ('', 'root', 'nexora-backup-revisado'):", "for component in ('',):")
    src=src.replace("component == 'nexora-backup-revisado'", "component == ''")
    src=src.replace('st.st_uid != 0 or st.st_gid != 0','st.st_uid != os.getuid() or st.st_gid != os.getgid()')
    src=src.replace('os.geteuid() != 0','os.geteuid() != os.getuid()')
    (root/'backup-admin-associacoes.py').write_text(src)
    for name in ('backup-associacoes-common.sh','backup-caminhos-seguros.py','backup-origens-seguras.py','backup-reducao-privilegios.manual.py'):
        (root/name).write_text('# simulado\n')
    fake='''/usr/bin/python3 -I -c 'import json,os; print(json.dumps({"env":dict(os.environ),"cwd":os.getcwd()}))'\n'''
    for name in ('backup-config-associacoes.sh','backup-mongo-associacoes.sh'):
        (root/name).write_text(fake)
    for name in ('backup-admin-associacoes.py',*mod.ARQUIVOS[1:]): (root/name).chmod(0o600)
    def build_manifest():
        p=root/'SHA256SUMS'; p.write_text(''.join(hashlib.sha256((root/n).read_bytes()).hexdigest()+'  '+n+'\n' for n in mod.ARQUIVOS)); p.chmod(0o600)
    build_manifest()
    env=os.environ.copy(); env.update(PATH='/desvio',BASH_ENV='/inexistente',ENV='/inexistente',PYTHONPATH='/inexistente',PYTHONHOME='/inexistente',GNUPGHOME='/inexistente',LD_PRELOAD='/inexistente',LD_LIBRARY_PATH='/inexistente')
    for typ in ('config','mongo'):
        p=subprocess.run(['/usr/bin/env','-i','/usr/bin/python3','-I',str(root/'backup-admin-associacoes.py'),typ]+(['--writes-paused'] if typ=='mongo' else []),env=env,cwd='/tmp',text=True,capture_output=True)
        assert p.returncode==0,p.stderr
        received=json.loads(p.stdout); e=received['env']
        assert received['cwd']=='/' and e['PATH']=='/usr/sbin:/usr/bin:/sbin:/bin' and e['HOME']=='/root' and e['GNUPGHOME']=='/root/.gnupg'
        assert not any(x in e for x in ('BASH_ENV','ENV','PYTHONPATH','PYTHONHOME','LD_PRELOAD','LD_LIBRARY_PATH'))
        print('OK fluxo administrativo',typ,'ambiente e cwd')
    root.chmod(0o777)
    p=subprocess.run(['/usr/bin/env','-i','/usr/bin/python3','-I',str(root/'backup-admin-associacoes.py'),'config'],capture_output=True)
    assert p.returncode != 0
    print('OK diretório administrativo inseguro recusado')
    root.chmod(0o700)
    for script in ('backup-config-associacoes.sh','backup-mongo-associacoes.sh'):
        p=subprocess.run(['/bin/bash',str(repo/'scripts'/script),'--confirmar-backup'],env={'NEXORA_ADMIN_AUTORIZADO':'1'},capture_output=True)
        assert p.returncode != 0 and b'recusada' in p.stderr
        print('OK execução do repositório recusada',script)
    (root/'backup-associacoes-common.sh').write_text('alterado')
    p=subprocess.run(['/usr/bin/env','-i','/usr/bin/python3','-I',str(root/'backup-admin-associacoes.py'),'config'],capture_output=True)
    assert p.returncode != 0
    print('OK entrada administrativa recusa alteração após revisão')
print('Total adicional: 6')
