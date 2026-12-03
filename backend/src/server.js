const app = require("./app");
const { port } = require("./config/env");
const { connectDatabase } = require("./config/database");
const { startSubscriptionRenewalSchedule } = require("./services/subscriptionRenewalJob");
const { startSmartAlertSchedule } = require("./jobs/smartAlertJob");
const { initWorkflowEngine } = require("./workflow/engine/workflowEngine");
const { enabled } = require("./config/safety");

async function bootstrap() {
  if (port !== 3060) throw new Error("A API Nexora Associações exige a porta 3060.");
  if (!process.env.JWT_SECRET || process.env.JWT_SECRET.length < 32 || process.env.JWT_SECRET === "dev_secret_change_me") throw new Error("JWT_SECRET forte é obrigatório.");
  await connectDatabase();
  if (enabled("NEXORA_RENEWAL_JOB_ENABLED")) startSubscriptionRenewalSchedule();
  if (enabled("NEXORA_ALERT_JOB_ENABLED")) startSmartAlertSchedule();
  if (enabled("NEXORA_WORKFLOWS_ENABLED")) initWorkflowEngine();

  app.listen(port, "127.0.0.1", () => {
    console.log(`[api] Associacao BolePix rodando na porta ${port}`);
  });
}

bootstrap().catch((error) => {
  console.error("[api] erro ao iniciar", error);
  process.exit(1);
});
