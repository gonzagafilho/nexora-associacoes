#!/usr/bin/env python3
"""Explicit future operation: configure only the dedicated API environment."""
import json, os, pathlib, re, secrets, tempfile, urllib.parse
if os.geteuid() != 0 or os.environ.get('NEXORA_ENV_CONFIRM') != 'DEDICATED_27018_BACKUP_VERIFIED':
    raise SystemExit('Requer root e confirmação explícita do backup verificado.')
p = pathlib.Path('/home/servidor-dcnet/apps/associacao-bolepix/backend/.env')
s = json.loads(pathlib.Path('/root/.secrets/nexora-associacoes/app.json').read_text())
if s.get('username') != 'nexora_associacoes_app' or not s.get('password'): raise SystemExit('Credencial inválida.')
uri = 'mongodb://' + urllib.parse.quote(s['username'],safe='') + ':' + urllib.parse.quote(s['password'],safe='') + '@127.0.0.1:27018/nexora_associacoes?authSource=nexora_associacoes'
flags = ['NEXORA_RENEWAL_JOB_ENABLED','NEXORA_ALERT_JOB_ENABLED','NEXORA_ALERTS_ENABLED','NEXORA_WORKFLOWS_ENABLED','NEXORA_PAYMENTS_ENABLED','NEXORA_WEBHOOKS_ENABLED','NEXORA_PUSH_ENABLED','NEXORA_PUBLIC_SIGNUP_ENABLED','NEXORA_PLATFORM_LOGIN_ENABLED']
keys = ['MONGO_URI','JWT_SECRET','PORT'] + flags
info=p.stat(); old=p.read_text(); lines=[x for x in old.splitlines() if not re.match(r'^\s*(?:export\s+)?(?:'+'|'.join(keys)+r')\s*=',x)]
lines += ['PORT=3060','MONGO_URI='+uri,'JWT_SECRET='+secrets.token_urlsafe(48)] + [k+'=false' for k in flags]
fd,tmp=tempfile.mkstemp(prefix='.env-preparado-',dir=p.parent)
try:
 os.fchmod(fd,0o600); os.fchown(fd,info.st_uid,info.st_gid)
 with os.fdopen(fd,'w') as f: f.write('\n'.join(lines)+'\n'); f.flush(); os.fsync(f.fileno())
 os.replace(tmp,p)
except BaseException:
 try: os.unlink(tmp)
 except FileNotFoundError: pass
 raise
print('Configuração atualizada; segredos não exibidos. Tokens anteriores foram invalidados.')
