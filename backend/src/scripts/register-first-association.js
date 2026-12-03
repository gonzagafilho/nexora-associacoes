// Interactive operator procedure; never called by API startup.
const { prompt, validatePassword } = require('./provision-platform-admin');
async function call(path, body, token) {
  const response = await fetch('http://127.0.0.1:3060'+path, { method:'POST', headers:{'content-type':'application/json',...(token?{authorization:'Bearer '+token}:{})},body:JSON.stringify(body) });
  const data=await response.json().catch(()=>({})); if(!response.ok) throw Error(`Operação recusada (HTTP ${response.status}).`); return data;
}
async function main() {
  if(process.env.NEXORA_FIRST_REAL_CONFIRM !== 'CREATE_REAL_ASSOCIATION' || !process.stdin.isTTY || !process.stdout.isTTY) throw Error('Requer confirmação explícita e terminal interativo.');
  const email=await prompt('E-mail SUPERADMIN: '), password=await prompt('Senha SUPERADMIN: ',true);
  const name=await prompt('Nome da associação real: '), slug=await prompt('Identificador único (minúsculas e hífens): ');
  const adminName=await prompt('Nome do administrador real: '), adminEmail=await prompt('E-mail do administrador real: ');
  const adminPassword=await prompt('Senha inicial do administrador: ',true), confirmation=await prompt('Confirme a senha inicial: ',true);
  if(adminPassword!==confirmation)throw Error('As senhas não coincidem.'); validatePassword(adminPassword);
  if((await prompt('Digite CRIAR para confirmar o cadastro real: ')) !== 'CRIAR')throw Error('Cadastro cancelado.');
  const session=await call('/api/platform-auth/login',{email,password});
  const result=await call('/api/platform-admin/associations',{name,slug,enabledModules:['core','associates','financial']},session.token);
  const id=String(result.association._id); console.log('Associação criada; identificador interno:',id);
  try { await call('/api/platform-admin/associations/'+encodeURIComponent(id)+'/admin',{name:adminName,email:adminEmail,password:adminPassword},session.token); }
  catch(e) { throw Error('Associação criada, mas o administrador não foi criado. Utilize a interface global para completar o cadastro.'); }
  await call('/api/platform-auth/logout',{},session.token); console.log('Administrador criado e sessão global revogada.');
}
if(require.main===module) main().catch(e=>{console.error(e.message);process.exitCode=1;});
