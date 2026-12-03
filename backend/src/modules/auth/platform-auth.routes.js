const express = require("express");
const bcrypt = require("bcryptjs");
const jwt = require("jsonwebtoken");
const PlatformAdmin = require("../../models/PlatformAdmin");
const PlatformAudit = require("../../models/PlatformAudit");
const { jwtSecret } = require("../../config/env");
const { enabled } = require("../../config/safety");
const loginLimit = require("../../services/auth/loginLimit");
const platformAuth = require("../../middlewares/platformAuth");
const router = express.Router();

router.post("/login", async (req, res) => {
  if (!enabled("NEXORA_PLATFORM_LOGIN_ENABLED")) return res.status(503).json({ ok: false, message: "Acesso de plataforma desabilitado." });
  try {
    if (!await loginLimit.consume("platform", req.ip || "unknown")) return res.status(429).json({ ok: false, message: "Muitas tentativas. Tente mais tarde." });
    const email = String(req.body?.email || "").trim().toLowerCase();
    const password = String(req.body?.password || "");
    const admin = await PlatformAdmin.findById("platform-superadmin").select("+passwordHash");
    const valid = admin && admin.status === "active" && admin.email === email && Buffer.byteLength(password, "utf8") <= 72 && await bcrypt.compare(password, admin.passwordHash);
    await PlatformAudit.create({ actor: "platform-superadmin", action: valid ? "login_success" : "login_failure" });
    if (!valid) return res.status(401).json({ ok: false, message: "Credenciais inválidas." });
    const token = jwt.sign({ sub: admin._id, scope: "platform", role: "superadmin", sv: admin.sessionVersion || 0 }, jwtSecret, { algorithm: "HS256", audience: "nexora-platform", issuer: "nexora-associacoes", expiresIn: "1h" });
    return res.json({ ok: true, token, role: "superadmin" });
  } catch (_) { return res.status(503).json({ ok: false, message: "Acesso de plataforma indisponível." }); }
});
router.post("/logout", platformAuth, async (req, res) => {
  try {
    const result = await PlatformAdmin.updateOne({ _id: req.user.id, status: "active" }, { $inc: { sessionVersion: 1 } });
    if (result.matchedCount !== 1) return res.status(401).json({ ok: false, message: "Sessão inválida." });
    return res.json({ ok: true });
  } catch (_) { return res.status(503).json({ ok: false, message: "Não foi possível revogar a sessão." }); }
});
router.get("/me", platformAuth, (req, res) => res.json({ ok: true, user: req.user }));
module.exports = router;
