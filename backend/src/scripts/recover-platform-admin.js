// Offline recovery: requires explicit operator confirmation and a stopped API.
const bcrypt = require("bcryptjs");
const mongoose = require("mongoose");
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
async function main() {
  if (process.env.NEXORA_RECOVERY_CONFIRM !== "OFFLINE_SUPERADMIN_RECOVERY" || !process.stdin.isTTY || !process.stdout.isTTY) throw new Error("Requer confirmação explícita, API parada e terminal interativo.");
  const password = await prompt("Nova senha do SUPERADMIN: ", true);
  const confirmation = await prompt("Confirme a nova senha: ", true);
  if (password !== confirmation) throw new Error("As senhas não coincidem.");
  validatePassword(password);
  await connectDatabase();
  try { await recover(password); console.log("Acesso recuperado; sessões anteriores revogadas."); }
  finally { await mongoose.disconnect(); }
}
if (require.main === module) main().catch(error => { console.error(error.message); process.exitCode = 1; });
module.exports = { recover };
