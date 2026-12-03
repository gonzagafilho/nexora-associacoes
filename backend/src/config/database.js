const mongoose = require("mongoose");
const { mongoUri } = require("./env");

function assertProductionDatabase(uri) {
  let parsed;
  try { parsed = new URL(uri); } catch (_) { throw new Error("MONGO_URI inválida ou ausente."); }
  if (parsed.protocol !== "mongodb:" || parsed.hostname !== "127.0.0.1" || parsed.port !== "27018" || parsed.pathname !== "/nexora_associacoes" || !parsed.username || !parsed.password || parsed.hash || parsed.searchParams.has("replicaSet") || parsed.searchParams.has("loadBalanced")) {
    throw new Error("MongoDB não autorizado: use a instância exclusiva 127.0.0.1:27018/nexora_associacoes com autenticação.");
  }
  const authSource = parsed.searchParams.get("authSource");
  if (authSource && authSource !== "nexora_associacoes") throw new Error("Banco de autenticação MongoDB não autorizado.");
  for (const key of parsed.searchParams.keys()) if (key !== "authSource") throw new Error("Opção MongoDB não autorizada.");
  if (parsed.searchParams.getAll("authSource").length > 1) throw new Error("Banco de autenticação MongoDB ambíguo.");
}

async function connectDatabase() {
  assertProductionDatabase(mongoUri);
  mongoose.set("strictQuery", true);
  await mongoose.connect(mongoUri, { directConnection: true, autoIndex: false, autoCreate: false });
  console.log("[database] MongoDB conectado");
}

module.exports = { connectDatabase, assertProductionDatabase };
