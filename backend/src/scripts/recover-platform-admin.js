// Offline recovery: requires explicit operator confirmation and a stopped API.
const bcrypt = require("bcryptjs");
const mongoose = require("mongoose");
const net = require("net");
const { connectDatabase } = require("../config/database");
const { prompt, validatePassword } = require("./provision-platform-admin");
const PlatformAdmin = require("../models/PlatformAdmin");
const PlatformAudit = require("../models/PlatformAudit");
async function recover(password) {
  validatePassword(password);
  const admin = await PlatformAdmin.findById("platform-superadmin").lean();
  if (!admin) throw new Error("SUPERADMIN não encontrado; use o provisionamento inicial.");
  await PlatformAudit.create({ actor: "offline-recovery", action: "recovery_started" });
  const hash = await bcrypt.hash(password, 12);
  const version = admin.sessionVersion || 0;
  const versionFilter = version === 0 ? { $or: [{ sessionVersion: 0 }, { sessionVersion: { $exists: false } }] } : { sessionVersion: version };
  const result = await PlatformAdmin.updateOne({ _id: admin._id, ...versionFilter }, { $set: { passwordHash: hash, status: "active" }, $inc: { sessionVersion: 1 } });
  if (result.matchedCount !== 1) throw new Error("Identidade alterada simultaneamente; repita após revisão.");
  await PlatformAudit.create({ actor: "offline-recovery", action: "recovery_completed" });
}
async function reserveApiPort(server = net.createServer()) {
  await new Promise((resolve, reject) => {
    server.once("error", reject);
    server.listen({ host: "::", port: 3060, ipv6Only: false, exclusive: true }, resolve);
  }).catch(() => { throw new Error("Porta 3060 ocupada ou indisponível; recuperação cancelada."); });
  return server;
}
async function main() {
  if (process.env.NEXORA_RECOVERY_CONFIRM !== "OFFLINE_SUPERADMIN_RECOVERY" || !process.stdin.isTTY || !process.stdout.isTTY) throw new Error("Requer confirmação explícita, API parada e terminal interativo.");
  // Hold the dual-stack port reservation throughout recovery, closing the race
  // between checking for a listener and changing the credential.
  const guard = await reserveApiPort();
  try {
    const password = await prompt("Nova senha do SUPERADMIN: ", true);
    const confirmation = await prompt("Confirme a nova senha: ", true);
    if (password !== confirmation) throw new Error("As senhas não coincidem.");
    validatePassword(password);
    await connectDatabase();
    try { await recover(password); console.log("Acesso recuperado; sessões anteriores revogadas."); }
    finally { await mongoose.disconnect(); }
  } finally { await new Promise(resolve => guard.close(resolve)); }
}
if (require.main === module) main().catch(error => { console.error(error.message); process.exitCode = 1; });
module.exports = { recover, reserveApiPort };
