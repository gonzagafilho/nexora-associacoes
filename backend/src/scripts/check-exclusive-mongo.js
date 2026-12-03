// Read-only preflight; run only on the already authorized dedicated service.
const fs = require("fs");
const mongoose = require("mongoose");
async function main() {
  const secret = JSON.parse(fs.readFileSync("/root/.secrets/nexora-associacoes/app.json", "utf8"));
  if (secret.username !== "nexora_associacoes_app" || !secret.password) throw Error("Credencial inválida.");
  const uri = `mongodb://${encodeURIComponent(secret.username)}:${encodeURIComponent(secret.password)}@127.0.0.1:27018/nexora_associacoes?authSource=nexora_associacoes`;
  await mongoose.connect(uri, { directConnection: true, autoIndex: false, autoCreate: false, serverSelectionTimeoutMS: 5000 });
  try {
    await mongoose.connection.db.admin().ping();
    const duplicates = await mongoose.connection.db.collection("tenants").aggregate([{ $group: { _id: "$slug", count: { $sum: 1 } } }, { $match: { count: { $gt: 1 } } }, { $count: "groups" }]).toArray();
    console.log("Banco exclusivo autenticado; identificadores duplicados:", duplicates[0]?.groups || 0);
    if (duplicates.length) process.exitCode = 1;
  } finally { await mongoose.disconnect(); }
}
if (require.main === module) main().catch(() => { console.error("Falha no preflight; verifique conexão e permissões sem expor credenciais."); process.exitCode = 1; });
