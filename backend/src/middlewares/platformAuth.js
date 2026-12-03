const jwt = require("jsonwebtoken");
const PlatformAdmin = require("../models/PlatformAdmin");
const { jwtSecret } = require("../config/env");
const { enabled } = require("../config/safety");

async function platformAuth(req, res, next) {
  if (!enabled("NEXORA_PLATFORM_LOGIN_ENABLED")) return res.status(503).json({ ok: false, message: "Acesso de plataforma desabilitado." });
  const header = req.headers.authorization || "";
  if (!header.startsWith("Bearer ")) return res.status(401).json({ ok: false, message: "Token não informado." });
  let payload;
  try { payload = jwt.verify(header.slice(7), jwtSecret, { algorithms: ["HS256"], audience: "nexora-platform", issuer: "nexora-associacoes" }); }
  catch (_) { return res.status(401).json({ ok: false, message: "Token inválido ou expirado." }); }
  if (payload.scope !== "platform" || payload.role !== "superadmin" || payload.sub !== "platform-superadmin") return res.status(403).json({ ok: false, message: "Acesso negado." });
  try {
    const admin = await PlatformAdmin.findOne({ _id: payload.sub, status: "active" }).lean();
    if (!admin) return res.status(401).json({ ok: false, message: "Identidade inativa." });
    const audit = await PlatformAdmin.updateOne({ _id: admin._id, status: "active" }, { $push: { audit: { $each: [{ action: "admin_route_access", method: req.method, path: req.path, at: new Date() }], $slice: -1000 } } });
    if (audit.matchedCount !== 1) return res.status(401).json({ ok: false, message: "Identidade inativa." });
    req.user = { id: admin._id, email: admin.email, role: "superadmin", scope: "platform" };
    return next();
  } catch (_) { return res.status(503).json({ ok: false, message: "Não foi possível validar o acesso." }); }
}
module.exports = platformAuth;
