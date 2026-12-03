const jwt = require("jsonwebtoken");
const { jwtSecret } = require("../config/env");
const User = require("../models/User");
const Tenant = require("../models/Tenant");

async function auth(req, res, next) {
  const header = req.headers.authorization || "";
  const token = header.startsWith("Bearer ") ? header.slice(7) : null;

  if (!token) {
    return res.status(401).json({ ok: false, message: "Token não informado." });
  }

  try {
    const payload = jwt.verify(token, jwtSecret, { algorithms: ["HS256"] });
    if (!payload.sub || !payload.tenantId || payload.scope === "platform") throw new Error("invalid scope");
    const user = await User.findOne({ _id: payload.sub, tenantId: payload.tenantId, status: "active" }).lean();
    const tenant = await Tenant.findOne({ _id: payload.tenantId, status: "active" }).lean();
    if (!user || !tenant || !Number.isSafeInteger(payload.sv) || payload.sv !== (user.sessionVersion || 0) || !["owner", "admin", "finance", "viewer"].includes(user.role)) throw new Error("inactive identity");

    req.user = {
      id: payload.sub,
      tenantId: payload.tenantId,
      role: user.role,
      email: user.email,
      enabledModules: Array.isArray(tenant.enabledModules) ? tenant.enabledModules : []
    };

    const method = String(req.method || "GET").toUpperCase();
    const path = String(req.originalUrl || req.url || "").split("?")[0];
    if (user.role === "finance" && /^\/api\/associates(?:\/|$)/.test(path)) return res.status(403).json({ ok: false, message: "Sem permissão para esta operação." });
    // Read-only identities are limited to their own session and branding until
    // all reads (some update records or trigger jobs) are reviewed.
    if (user.role === "viewer" && path !== "/api/auth/logout" && !/^\/api\/(me|tenant\/branding)(\/|$)/.test(path)) {
      return res.status(403).json({ ok: false, message: "Sem permissão para esta operação." });
    }
    if (!["GET", "HEAD", "OPTIONS"].includes(method) && !["owner", "admin"].includes(user.role)) {
      const ownNotifications = path === "/api/auth/logout" || /^\/api\/(notifications|push)(\/|$)/.test(path);
      const financeOperation = user.role === "finance" && /^\/api\/(financial|invoices|pix)(\/|$)/.test(path);
      if (!ownNotifications && !financeOperation) return res.status(403).json({ ok: false, message: "Sem permissão para esta operação." });
    }

    return next();
  } catch (error) {
    if (/^(Mongo|Mongoose)/.test(error.name || "")) return res.status(503).json({ ok: false, message: "Não foi possível validar a sessão." });
    return res.status(401).json({ ok: false, message: "Token inválido ou expirado." });
  }
}

module.exports = auth;
