const test = require("node:test");
const assert = require("node:assert/strict");
const { assertProductionDatabase } = require("../src/config/database");
const { enabled, requireCapability } = require("../src/config/safety");

test("database guard only permits the authenticated dedicated endpoint", () => {
  assert.doesNotThrow(() => assertProductionDatabase("mongodb://app:secret@127.0.0.1:27018/nexora_associacoes?authSource=nexora_associacoes"));
  for (const uri of ["", "mongodb://app:secret@127.0.0.1:27017/dcnet", "mongodb://app:secret@localhost:27018/nexora_associacoes", "mongodb://127.0.0.1:27018/nexora_associacoes", "mongodb://app:secret@127.0.0.1:27018/nexora_associacoes?authSource=admin", "mongodb://app:secret@127.0.0.1:27018/nexora_associacoes?proxyHost=example.com", "mongodb://app:secret@127.0.0.1:27018/nexora_associacoes?authSource=nexora_associacoes&authSource=admin", "mongodb://app:secret@127.0.0.1:27018,evil:27018/nexora_associacoes"]) assert.throws(() => assertProductionDatabase(uri));
});

test("capabilities are off unless explicitly enabled", () => {
  const name = "NEXORA_UNIT_SAFETY_FLAG";
  for (const value of [undefined, "false", "TRUE", "1", ""]) {
    if (value === undefined) delete process.env[name]; else process.env[name] = value;
    assert.equal(enabled(name), false);
    assert.throws(() => requireCapability(name), { statusCode: 503 });
  }
  process.env[name] = "true";
  assert.equal(enabled(name), true);
  delete process.env[name];
});

test("external effects are blocked before network or database access", async () => {
  delete process.env.NEXORA_PAYMENTS_ENABLED;
  delete process.env.NEXORA_WORKFLOWS_ENABLED;
  delete process.env.NEXORA_ALERTS_ENABLED;
  delete process.env.NEXORA_PUSH_ENABLED;
  await assert.rejects(require("../src/services/mercadopago/tenantMercadoPagoService").mercadoPagoRequest("/test", "dummy"), { statusCode: 503 });
  await assert.rejects(require("../src/workflow/engine/workflowRunner").executeWorkflow({}), { statusCode: 503 });
  await assert.rejects(require("../src/services/notifications/smartAlertService").runSmartAlerts(), { statusCode: 503 });
  const push = require("../src/services/push/pushNotificationService");
  assert.equal((await push.sendToSubscriptions([], {})).enabled, false);
});

test("webhook is rejected before processing", async () => {
  delete process.env.NEXORA_WEBHOOKS_ENABLED;
  let status;
  let body;
  const res = { status(n) { status = n; return this; }, json(value) { body = value; return this; } };
  await require("../src/modules/pix/pix.routes").mercadoPagoWebhook({ body: {} }, res);
  assert.equal(status, 503);
  assert.equal(body.ok, false);
});
