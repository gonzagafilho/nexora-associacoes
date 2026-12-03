#!/usr/bin/env python3
"""Publish only this site's preapproved build; no service reloads."""
import ctypes
import errno
import fcntl
import hashlib
import json
import os
from pathlib import Path
import pwd
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import time

ROOT = Path('/home/servidor-dcnet/apps/associacao-bolepix')
DIST = ROOT / 'frontend-admin/dist'
APPROVED = ROOT / 'scripts/frontend-approved.sha256'
WEB = Path('/var/www/associacoes-nexoracloud')
BACKUPS = Path('/home/servidor-dcnet/backups/nexora-associacoes')
DOMAIN = 'associacoes.nexoracloud.com.br'

def run(*args, **kw):
    return subprocess.run(args, check=True, **kw)

def digest(p):
    h = hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda: f.read(1024 * 1024), b''): h.update(b)
    return h.hexdigest()

def inventory(root):
    result = {}
    for parent, dirs, files in os.walk(root, followlinks=False):
        for name in dirs + files:
            p = Path(parent) / name
            s = p.lstat()
            if stat.S_ISLNK(s.st_mode) or not (stat.S_ISREG(s.st_mode) or stat.S_ISDIR(s.st_mode)):
                raise RuntimeError('Link ou arquivo especial não permitido: ' + str(p))
            result[str(p.relative_to(root))] = {
                'mode': stat.S_IMODE(s.st_mode), 'uid': s.st_uid, 'gid': s.st_gid,
                'type': 'directory' if stat.S_ISDIR(s.st_mode) else 'file',
                **({'sha256': digest(p), 'size': s.st_size} if stat.S_ISREG(s.st_mode) else {})
            }
    return result

def inode(p):
    s = p.stat()
    return [s.st_dev, s.st_ino]

def exchange(a, b):
    libc = ctypes.CDLL(None, use_errno=True)
    if not hasattr(libc, 'renameat2'): raise RuntimeError('renameat2 indisponível; publicação cancelada.')
    fn = libc.renameat2
    fn.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
    if fn(-100, os.fsencode(a), -100, os.fsencode(b), 2) != 0:
        e = ctypes.get_errno()
        raise OSError(e, os.strerror(e))

def state_write(folder, data):
    tmp = folder / 'estado.tmp'
    with tmp.open('w') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.flush(); os.fsync(f.fileno())
    os.replace(tmp, folder / 'estado.json')
    fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
    try: os.fsync(fd)
    finally: os.close(fd)

def check_build():
    expected = {}
    for line in APPROVED.read_text().splitlines():
        h, name = line.split('  ', 1)
        if name.startswith('/') or '..' in Path(name).parts: raise RuntimeError('Manifesto inválido')
        if name in expected or len(h) != 64 or any(c not in '0123456789abcdef' for c in h): raise RuntimeError('Manifesto inválido')
        expected[name] = h
    actual = inventory(DIST)
    actual_files = {k: v['sha256'] for k, v in actual.items() if v['type'] == 'file'}
    required = {'index.html', 'platform.html', 'assets/app.js', 'assets/platform.js', 'assets/api.js', 'assets/styles.css', 'assets/branding-extra.css', 'manifest.webmanifest', 'service-worker.js', 'nexora-logo.png'}
    if not required.issubset(expected) or actual_files != expected: raise RuntimeError('Build difere do manifesto aprovado ou faltam arquivos obrigatórios.')
    return expected

def service_state():
    for service in ('mongod.service', 'mongod-nexora-associacoes.service'):
        run('systemctl', 'is-active', '--quiet', service)
    output = subprocess.check_output(['ss', '-H', '-ltn'], text=True)
    ports = set()
    for line in output.splitlines():
        parts = line.split()
        if len(parts) >= 4:
            try: ports.add(int(parts[3].rsplit(':', 1)[1]))
            except (ValueError, IndexError): pass
    if not {27017, 27018}.issubset(ports) or 3060 in ports:
        raise RuntimeError('Estado das portas 27017/27018/3060 não corresponde ao esperado.')

def validate_http():
    checks = [('/', 'text/html'), ('/admin/', 'text/html'), ('/admin/platform.html', 'text/html'), ('/admin/assets/platform.js', 'javascript'),
              ('/admin/assets/styles.css', 'text/css'), ('/admin/assets/branding-extra.css', 'text/css'),
              ('/admin/assets/app.js', 'javascript'), ('/admin/assets/api.js', 'javascript'),
              ('/nexora-logo.png', 'image/png'), ('/manifest.webmanifest', 'application/manifest+json'),
              ('/service-worker.js', 'javascript')]
    for uri, mime in checks:
        response = subprocess.check_output(['curl', '--noproxy', '*', '--resolve', f'{DOMAIN}:443:127.0.0.1',
            '--max-time', '10', '-sS', '-o', '/dev/null', '-w', '%{http_code} %{content_type}', f'https://{DOMAIN}{uri}'], text=True)
        if not response.startswith('200 ') or mime not in response.lower():
            raise RuntimeError(f'Validação HTTP falhou: {uri}: {response}')
        print('HTTP OK', uri, response, flush=True)
    for uri, relative in [('/', 'index.html'), ('/admin/', 'index.html'), ('/admin/platform.html', 'platform.html'), ('/admin/assets/platform.js', 'assets/platform.js'),
                          ('/admin/assets/styles.css', 'assets/styles.css'),
                          ('/admin/assets/branding-extra.css', 'assets/branding-extra.css'),
                          ('/admin/assets/app.js', 'assets/app.js'), ('/admin/assets/api.js', 'assets/api.js'),
                          ('/nexora-logo.png', 'nexora-logo.png'), ('/manifest.webmanifest', 'manifest.webmanifest'),
                          ('/service-worker.js', 'service-worker.js')]:
        data = subprocess.check_output(['curl', '--noproxy', '*', '--resolve', f'{DOMAIN}:443:127.0.0.1',
            '--max-time', '15', '-fsS', '-H', 'Cache-Control: no-cache', f'https://{DOMAIN}{uri}'])
        if hashlib.sha256(data).hexdigest() != digest(DIST / relative):
            raise RuntimeError('Conteúdo HTTP difere do build: ' + uri)

def install_preserving(source, destination):
    if destination.exists():
        old = destination.lstat()
        if not stat.S_ISREG(old.st_mode): raise RuntimeError('Destino não é arquivo regular: ' + str(destination))
        mode, uid, gid = stat.S_IMODE(old.st_mode), old.st_uid, old.st_gid
    else:
        parent = destination.parent.stat()
        mode, uid, gid = 0o644, parent.st_uid, parent.st_gid
    fd, name = tempfile.mkstemp(prefix='.nexora-file-', dir=destination.parent)
    try:
        with os.fdopen(fd, 'wb') as out, source.open('rb') as inp:
            shutil.copyfileobj(inp, out)
            out.flush(); os.fsync(out.fileno())
            os.fchown(out.fileno(), uid, gid); os.fchmod(out.fileno(), mode)
        os.replace(name, destination)
    finally:
        if os.path.exists(name): os.unlink(name)

def rollback(folder, force=False):
    data = json.loads((folder / 'estado.json').read_text())
    stage = Path(data['stage'])
    if stage.name != 'site' or stage.parent.parent != WEB.parent or not stage.parent.name.startswith('.nexora-release-'):
        raise RuntimeError('Caminho de retorno inválido.')
    if inode(WEB) == data['original_inode']:
        print('Árvore original já está ativa; nenhuma troca necessária.')
        return
    if inode(WEB) != data['new_inode'] or inode(stage) != data['original_inode']:
        raise RuntimeError('Inodes divergentes; revisão manual necessária.')
    if not force and inventory(WEB) != data['published_inventory']:
        raise RuntimeError('Arquivos publicados mudaram; não sobrescrever alterações posteriores.')
    exchange(WEB, stage)
    data['status'] = 'rolled_back'
    state_write(folder, data)
    print('Rollback concluído. Ambas as árvores foram preservadas.')

def publish():
    if os.geteuid() != 0: raise RuntimeError('Execute como root.')
    if not WEB.is_dir() or WEB.is_symlink() or not (WEB / 'admin').is_dir() or (WEB / 'admin').is_symlink():
        raise RuntimeError('Árvore ou diretório admin inesperado; publicação cancelada.')
    check_build()
    nginx_conf = Path('/etc/nginx/nginx.conf').read_text()
    import re
    match = re.search(r'^\s*user\s+([^;\s]+)', nginx_conf, re.M)
    if not match: raise RuntimeError('Usuário do Nginx não identificado na configuração principal.')
    user = pwd.getpwnam(match.group(1))
    before = inventory(WEB)
    BACKUPS.mkdir(parents=True, exist_ok=True, mode=0o700)
    folder = Path(tempfile.mkdtemp(prefix='frontend-atomico-', dir=BACKUPS))
    print('BACKUP:', folder, flush=True)
    with tarfile.open(folder / 'publicacao-anterior.tar.gz', 'w:gz') as archive:
        archive.add(WEB, arcname=WEB.name, recursive=True)
    with tarfile.open(folder / 'publicacao-anterior.tar.gz', 'r:gz') as archive:
        for name, item in before.items():
            member = archive.getmember(WEB.name + '/' + name)
            if item['type'] == 'file':
                content = archive.extractfile(member)
                h = hashlib.sha256()
                for block in iter(lambda: content.read(1024 * 1024), b''): h.update(block)
                if h.hexdigest() != item['sha256']: raise RuntimeError('Verificação do backup falhou: ' + name)
    (folder / 'SHA256SUMS').write_text(digest(folder / 'publicacao-anterior.tar.gz') + '  publicacao-anterior.tar.gz\n')
    (folder / 'inventario-anterior.json').write_text(json.dumps(before, ensure_ascii=False, indent=2))
    stage_parent = Path(tempfile.mkdtemp(prefix='.nexora-release-', dir='/var/www'))
    stage_parent.chmod(0o755)
    stage = stage_parent / 'site'
    run('cp', '-a', '--', str(WEB), str(stage))
    if inventory(WEB) != before or inventory(stage) != before: raise RuntimeError('Árvore mudou durante a cópia; cancelado.')
    for relative in check_build():
        for destination in (stage / relative, stage / 'admin' / relative):
            if not destination.parent.is_dir(): raise RuntimeError('Diretório de destino ausente: ' + str(destination.parent))
            install_preserving(DIST / relative, destination)
    for relative in check_build():
        for dest in (stage / relative, stage / 'admin' / relative):
            run('setpriv', '--reuid', str(user.pw_uid), '--regid', str(user.pw_gid), '--clear-groups', 'test', '-r', str(dest))
            if digest(dest) != digest(DIST / relative): raise RuntimeError('Cópia divergente: ' + str(dest))
    if inventory(WEB) != before: raise RuntimeError('Publicação alterada durante a preparação; cancelado.')
    staged = inventory(stage)
    for name, previous in before.items():
        if name not in staged: raise RuntimeError('Arquivo preexistente ausente: ' + name)
        for key in ('mode', 'uid', 'gid', 'type'):
            if staged[name][key] != previous[key]: raise RuntimeError('Metadados alterados: ' + name)
        if name not in check_build() and not (name.startswith('admin/') and name[6:] in check_build()) and staged[name] != previous:
            raise RuntimeError('Arquivo preexistente alterado: ' + name)
    data = {'status': 'prepared', 'stage': str(stage), 'original_inode': inode(WEB),
            'new_inode': inode(stage), 'published_inventory': staged}
    state_write(folder, data)
    exchanged = False
    try:
        exchange(WEB, stage); exchanged = True
        stage_parent.chmod(0o700)
        data['status'] = 'published'; state_write(folder, data)
        validate_http()
        data['status'] = 'validated'; state_write(folder, data)
        print('PUBLICAÇÃO VALIDADA. Backup e árvore anterior:', folder, stage)
    except BaseException:
        if exchanged: rollback(folder)
        raise

def main():
    if os.geteuid() != 0: raise RuntimeError('Execute como root.')
    BACKUPS.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (BACKUPS / '.frontend-publicacao.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if sys.argv[1:] == ['publish']: publish()
        elif len(sys.argv) == 3 and sys.argv[1] == 'rollback':
            folder = Path(sys.argv[2]).resolve()
            if folder.parent != BACKUPS.resolve() or not folder.name.startswith('frontend-atomico-'): raise RuntimeError('Backup inválido.')
            rollback(folder)
        else: raise RuntimeError('Uso: publicar-frontend-atomico.py publish | rollback CAMINHO_BACKUP')

if __name__ == '__main__':
    try: main()
    except Exception as exc:
        print('FALHA:', exc, file=sys.stderr)
        sys.exit(1)
