process.env.JWT_SECRET = "unit-test-secret-not-used-in-production-123456";
const test = require("node:test");
const assert = require("node:assert/strict");
const jwt = require("jsonwebtoken");
const User = require("../src/models/User");
const Tenant = require("../src/models/Tenant");
const PlatformAdmin = require("../src/models/PlatformAdmin");
const PlatformAudit = require("../src/models/PlatformAudit");
const auth = require("../src/middlewares/auth");
const platformAuth = require("../src/middlewares/platformAuth");
const { validatePassword, provision } = require("../src/scripts/provision-platform-admin");

function response() { return { code: 200, status(n) { this.code = n; return this; }, json(b) { this.body = b; return this; } }; }
function token(payload, opts = {}) { return jwt.sign({ sv: 0, ...payload }, process.env.JWT_SECRET, { expiresIn: "1h", ...opts }); }

test("tenant authentication checks current association, user and role", async () => {
  const originalUser = User.findOne, originalTenant = Tenant.findOne;
  try {
    let user = { role: "viewer", email: "test@example.invalid" };
    User.findOne = filter => ({ lean: async () => filter.tenantId === "tenant-a" ? user : null });
    Tenant.findOne = filter => ({ lean: async () => filter._id === "tenant-a" ? { status: "active" } : null });
    let req = { headers: { authorization: "Bearer " + token({ sub: "user-a", tenantId: "tenant-a", role: "owner" }) }, method: "POST", originalUrl: "/api/associates" }, res = response(), next = false;
    await auth(req, res, () => { next = true; });
    assert.equal(res.code, 403); assert.equal(next, false); assert.equal(req.user.role, "viewer");
    user = { role: "owner", email: "test@example.invalid" }; res = response(); next = false;
    await auth(req, res, () => { next = true; }); assert.equal(next, true);
    req.headers.authorization = "Bearer " + token({ sub: "user-a", tenantId: "tenant-b" }); res = response(); next = false;
    await auth(req, res, () => { next = true; }); assert.equal(res.code, 401); assert.equal(next, false);
    req.headers.authorization = "Bearer " + token({ sub: "user-a", tenantId: "tenant-a", scope: "platform" }); res = response();
    await auth(req, res, () => assert.fail()); assert.equal(res.code, 401);
    req.headers.authorization = "Bearer " + jwt.sign({ sub: "user-a", tenantId: "tenant-a" }, process.env.JWT_SECRET, { expiresIn: -1 }); res = response();
    await auth(req, res, () => assert.fail()); assert.equal(res.code, 401);
    req.headers.authorization = "Bearer invalid"; res = response();
    await auth(req, res, () => assert.fail()); assert.equal(res.code, 401);
  } finally { User.findOne = originalUser; Tenant.findOne = originalTenant; }
});

test("tenant authentication denies absent credentials, disabled users and disabled associations", async () => {
  const originalUser = User.findOne, originalTenant = Tenant.findOne;
  try {
    let req = { headers: {}, method: "GET", originalUrl: "/api/me" }, res = response();
    await auth(req, res, () => assert.fail());
    assert.equal(res.code, 401);
    req.headers.authorization = "Bearer " + token({ sub: "user-a", tenantId: "tenant-a" });
    User.findOne = () => ({ lean: async () => null });
    Tenant.findOne = () => ({ lean: async () => ({ status: "active" }) });
    res = response(); await auth(req, res, () => assert.fail()); assert.equal(res.code, 401);
    User.findOne = () => ({ lean: async () => ({ role: "admin" }) });
    Tenant.findOne = () => ({ lean: async () => null });
    res = response(); await auth(req, res, () => assert.fail()); assert.equal(res.code, 401);
  } finally { User.findOne = originalUser; Tenant.findOne = originalTenant; }
});

test("read-only role cannot access billing or financial data or trigger read side effects", async () => {
  const originalUser = User.findOne, originalTenant = Tenant.findOne;
  try {
    User.findOne = () => ({ lean: async () => ({ role: "viewer", email: "reader@example.invalid" }) });
    Tenant.findOne = () => ({ lean: async () => ({ status: "active" }) });
    for (const path of ["/api/invoices", "/api/financial/summary", "/api/notifications"]) {
      const req = { headers: { authorization: "Bearer " + token({ sub: "user-a", tenantId: "tenant-a", role: "owner" }) }, method: "GET", originalUrl: path }, res = response();
      await auth(req, res, () => assert.fail()); assert.equal(res.code, 403);
    }
  } finally { User.findOne = originalUser; Tenant.findOne = originalTenant; }
});
test("finance identity cannot access association member records", async () => {
  const originalUser=User.findOne, originalTenant=Tenant.findOne;
  try {
    User.findOne=()=>({lean:async()=>({role:"finance"})}); Tenant.findOne=()=>({lean:async()=>({status:"active"})});
    const req={headers:{authorization:"Bearer "+token({sub:"u",tenantId:"t"})},method:"GET",originalUrl:"/api/associates"},res=response();
    await auth(req,res,()=>assert.fail()); assert.equal(res.code,403);
  } finally { User.findOne=originalUser; Tenant.findOne=originalTenant; }
});

test("generic modules are blocked before their routers", () => {
  const app = require("../src/app");
  const guard = app._router.stack.find(layer => layer.name === "<anonymous>" && layer.regexp.test("/api/workflows"));
  assert.ok(guard);
  for (const path of ["/api/workflows", "/api/ai", "/api/agents", "/api/memory", "/api/system", "/api/platform", "/api/bi"]) {
    assert.equal(guard.match(path), true);
    const res = response(); guard.handle({}, res); assert.equal(res.code, 503);
  }
});

test("modules without an explicit grant are denied", async () => {
  const requireModule = require("../src/middlewares/requireModule");
  const guard = requireModule("financial");
  let res = response();
  await guard({ user: { tenantId: "tenant-a", enabledModules: [] } }, res, () => assert.fail());
  assert.equal(res.code, 403);
  res = response(); let allowed = false;
  await guard({ user: { tenantId: "tenant-a", enabledModules: ["financial"] } }, res, () => { allowed = true; });
  assert.equal(allowed, true);
});

test("revoked session version is rejected even if the JWT has not expired", async () => {
  const oldUser = User.findOne, oldTenant = Tenant.findOne;
  try {
    User.findOne = () => ({ lean: async () => ({ role: "owner", sessionVersion: 1 }) });
    Tenant.findOne = () => ({ lean: async () => ({ status: "active" }) });
    const req = { headers: { authorization: "Bearer " + token({ sub: "user-a", tenantId: "tenant-a" }) }, method: "GET", originalUrl: "/api/me" }, res = response();
    await auth(req, res, () => assert.fail()); assert.equal(res.code, 401);
  } finally { User.findOne = oldUser; Tenant.findOne = oldTenant; }
});

test("global routes reject association JWT and accept only active platform identity", async () => {
  const find = PlatformAdmin.findOne, audit = PlatformAudit.create;
  process.env.NEXORA_PLATFORM_LOGIN_ENABLED = "true";
  try {
    PlatformAdmin.findOne = () => ({ lean: async () => ({ _id: "platform-superadmin", email: "root@example.invalid" }) });
    PlatformAudit.create = async () => ({});
    let req = { headers: { authorization: "Bearer " + token({ sub: "user-a", tenantId: "tenant-a", role: "owner" }) } }, res = response();
    await platformAuth(req, res, () => assert.fail()); assert.equal(res.code, 401);
    req.headers.authorization = "Bearer " + token({ sub: "platform-superadmin", scope: "platform", role: "superadmin" }, { audience: "nexora-platform", issuer: "nexora-associacoes" });
    res = response(); let next = false; await platformAuth(req, res, () => { next = true; }); assert.equal(next, true);
    PlatformAdmin.findOne = () => ({ lean: async () => null }); res = response();
    await platformAuth(req, res, () => assert.fail()); assert.equal(res.code, 401);
  } finally { PlatformAdmin.findOne = find; PlatformAudit.create = audit; delete process.env.NEXORA_PLATFORM_LOGIN_ENABLED; }
});

test("provisioning requires strong password and fixed singleton identity", async () => {
  assert.throws(() => validatePassword("short"));
  let captured; const create = PlatformAdmin.create;
  try { PlatformAdmin.create = async data => { captured = data; }; await provision({ email: "root@example.invalid", password: "test-only-long-password" }); }
  finally { PlatformAdmin.create = create; }
  assert.equal(captured._id, "platform-superadmin"); assert.notEqual(captured.passwordHash, "test-only-long-password"); assert.equal(captured.audit[0].action, "provisioned");
});
