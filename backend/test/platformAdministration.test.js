process.env.JWT_SECRET = "unit-test-only-secret-at-least-32-bytes";
const test = require("node:test");
const assert = require("node:assert/strict");
const routes = require("../src/modules/platform-admin/associations.routes");
const Tenant = require("../src/models/Tenant");
const User = require("../src/models/User");
const AuthAttempt = require("../src/models/AuthAttempt");
const limit = require("../src/services/auth/loginLimit");
const PlatformAdmin = require("../src/models/PlatformAdmin");
const PlatformAudit = require("../src/models/PlatformAudit");
const { recover } = require("../src/scripts/recover-platform-admin");
function response() { return { code: 200, status(n) { this.code=n; return this; }, json(value) { this.body=value; return this; } }; }
function handler(method, path) { return routes.stack.find(l => l.route?.path === path && l.route.methods[method]).route.stack.at(-1).handle; }
test("association input requires explicit allowed modules and canonical identifier", () => {
  assert.throws(() => routes.validateAssociation({ name: "Associação", slug: "INVALID", enabledModules:["core"] }));
  assert.throws(() => routes.validateAssociation({ name: "Associação", slug: "associacao", enabledModules:["core","unknown"] }));
  assert.deepEqual(routes.validateAssociation({ name:" Associação ", slug:"associacao", enabledModules:["core","financial","financial"] }), { name:"Associação", slug:"associacao", enabledModules:["core","financial"] });
});
test("association creation reports unique identifier conflicts", async () => {
  const old = Tenant.create;
  try { Tenant.create = async () => { const e = Error(); e.code=11000; throw e; }; const res=response(); await handler("post","/associations")({ body:{name:"Associação",slug:"associacao",enabledModules:["core"]} },res); assert.equal(res.code,409); }
  finally { Tenant.create=old; }
});
test("persistent login limit uses an atomic counter and fails after five attempts", async () => {
  const old=AuthAttempt.findOneAndUpdate; let count=0;
  try { AuthAttempt.findOneAndUpdate = (_filter, update) => ({ lean: async () => { assert.equal(update.$inc.count,1); return {count:++count}; } }); for(let i=0;i<5;i++)assert.equal(await limit.consume("association","test-ip",0),true); assert.equal(await limit.consume("association","test-ip",0),false); }
  finally { AuthAttempt.findOneAndUpdate=old; }
});
test("administrator recovery scopes the update to the association and revokes sessions", async () => {
  const old=User.updateOne; let captured;
  try {
    User.updateOne = async (filter, update) => { captured={filter,update}; return {matchedCount:0}; };
    const res=response();
    await handler("post","/associations/:id/admin/:userId/reset-password")({ params:{id:"507f1f77bcf86cd799439011",userId:"507f1f77bcf86cd799439012"}, body:{password:"test-only-password-long"} },res);
    assert.equal(res.code,404); assert.equal(captured.filter.tenantId,"507f1f77bcf86cd799439011"); assert.equal(captured.update.$inc.sessionVersion,1);
  } finally { User.updateOne=old; }
});
test("offline platform recovery revokes sessions and audits the operation", async () => {
  const find=PlatformAdmin.findById, update=PlatformAdmin.updateOne, audit=PlatformAudit.create; const events=[]; let change;
  try {
    PlatformAdmin.findById=()=>({lean:async()=>({_id:"platform-superadmin",sessionVersion:2})});
    PlatformAdmin.updateOne=async (filter, data)=>{change={filter,data};return {matchedCount:1};};
    PlatformAudit.create=async value=>{events.push(value.action);};
    await recover("test-only-long-password");
    assert.equal(change.filter.sessionVersion,2); assert.equal(change.data.$inc.sessionVersion,1);
    assert.deepEqual(events,["recovery_started","recovery_completed"]);
  } finally { PlatformAdmin.findById=find; PlatformAdmin.updateOne=update; PlatformAudit.create=audit; }
});
