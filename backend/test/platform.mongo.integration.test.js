// Optional, explicitly authorized disposable database only. Never targets production.
const test = require("node:test");
const assert = require("node:assert/strict");
const mongoose = require("mongoose");
const Tenant = require("../src/models/Tenant");
const enabled = process.env.NEXORA_INTEGRATION_CONFIRM === "DISPOSABLE_DATABASE_ONLY";
test("concurrent association identifiers are unique in an explicitly authorized disposable database", { skip: !enabled }, async () => {
  const uri = process.env.NEXORA_INTEGRATION_MONGO_URI || "";
  let u; try { u = new URL(uri); } catch (_) { throw new Error("URI de teste inválida."); }
  if (u.protocol !== "mongodb:" || u.hostname !== "127.0.0.1" || !u.port || ["27017", "27018"].includes(u.port) || !/^\/nexora_associacoes_test_[a-z0-9_]+$/.test(u.pathname)) throw new Error("Destino de teste não autorizado.");
  await mongoose.connect(uri, { autoIndex: false, autoCreate: false, directConnection: true });
  try {
    await Tenant.createCollection(); await Tenant.createIndexes();
    const slug = "teste-concorrente-" + Date.now();
    const results = await Promise.allSettled([Tenant.create({ name:"Teste", slug }), Tenant.create({ name:"Teste", slug })]);
    assert.equal(results.filter(x => x.status === "fulfilled").length, 1);
    assert.equal(results.filter(x => x.status === "rejected" && x.reason.code === 11000).length, 1);
    await Tenant.deleteMany({ slug });
  } finally { await mongoose.disconnect(); }
});
