const test = require("node:test");
const assert = require("node:assert/strict");
const policy = require("../src/middlewares/initialRoutePolicy");
function decision(method, path) { let allowed = false; const res={code:200,status(n){this.code=n;return this;},json(){return this;}}; policy({method,path},res,()=>{allowed=true;});return {allowed,code:res.code}; }
test("initial route policy only allows explicitly listed methods and paths", () => {
  for (const [m,p] of [["GET","/health"],["POST","/api/auth/login"],["GET","/api/financial/summary"],["POST","/api/associates"],["GET","/api/platform-admin/associations"]]) assert.equal(decision(m,p).allowed,true);
  for (const [m,p] of [["GET","/api/ai/context"],["POST","/api/financial/transactions"],["POST","/api/pix/invoices/123/mercadopago"],["POST","/api/bolepix/webhooks/mercadopago"],["GET","/api/notifications"],["GET","/api/associates/not-an-id"],["PUT","/api/financial/summary"],["GET","/api/platform-admin/associations/other/admins"],["HEAD","/health"]]) assert.deepEqual(decision(m,p),{allowed:false,code:503});
});
test("recovery refuses an unavailable port before any database operation", async () => {
  const { reserveApiPort } = require("../src/scripts/recover-platform-admin"); let onerror; const fake={once(_event,cb){onerror=cb;},listen(options){assert.equal(options.port,3060);assert.equal(options.ipv6Only,false);onerror(Error("occupied"));}};
  await assert.rejects(reserveApiPort(fake),/ocupada/);
});
