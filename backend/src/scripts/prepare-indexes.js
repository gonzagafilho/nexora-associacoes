// Dry-run by default. Never drops or synchronizes existing indexes.
const path = require("path");
const mongoose = require("mongoose");
const { connectDatabase } = require("../config/database");

function inventory() {
  const names = ["AuthAttempt", "PlatformAdmin", "PlatformAudit", "Tenant", "User", "TenantBranding", "TenantBillingSettings", "TenantMercadoPagoSettings", "TenantSubscription", "SaasModule", "Associate", "Invoice", "InvoicePix", "Payment", "PaymentGatewayTransaction", "FinancialTransaction", "AuditLog", "BillingAuditLog", "OsEventLog", "Notification", "PushSubscription"];
  for (const name of names) require(path.join(__dirname, "..", "models", name));
  return names.map(name => mongoose.model(name)).sort((a, b) => a.modelName.localeCompare(b.modelName));
}

async function main() {
  const models = inventory();
  for (const model of models) {
    const seen = new Set();
    for (const [keys] of model.schema.indexes()) {
      const id = JSON.stringify(keys);
      if (seen.has(id)) throw new Error(`Índice duplicado em ${model.modelName}: ${id}`);
      seen.add(id);
    }
    console.log(JSON.stringify({ model: model.modelName, collection: model.collection.name, indexes: model.schema.indexes() }));
  }
  if (!process.argv.includes("--apply")) return;
  if (process.env.NEXORA_INDEX_APPLY_CONFIRM !== "nexora_associacoes:27018") throw new Error("Confirmação explícita ausente.");
  await connectDatabase();
  try {
    for (const model of models) {
      try { await model.createCollection(); } catch (e) { if (e.code !== 48 && e.codeName !== "NamespaceExists") throw e; }
      await model.createIndexes();
      console.log(`OK ${model.collection.name}`);
    }
  } finally { await mongoose.disconnect(); }
}

if (require.main === module) main().catch(error => { console.error(error.message); process.exitCode = 1; });
module.exports = { inventory };
