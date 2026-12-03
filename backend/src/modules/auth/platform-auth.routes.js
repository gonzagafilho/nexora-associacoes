const express = require("express");
const bcrypt = require("bcryptjs");
const jwt = require("jsonwebtoken");
const PlatformAdmin = require("../../models/PlatformAdmin");
const { jwtSecret } = require("../../config/env");
const { enabled } = require("../../config/safety");
const router = express.Router();
const attempts = new Map();

router.post("/login", async (req, res) => {
  if (!enabled("NEXORA_PLATFORM_LOGIN_ENABLED")) return res.status(503).json({ ok: false, message: "Acesso de plataforma desabilitado." });
  const now = Date.now();
  for (const [key, value] of attempts) if (value.until <= now) attempts.delete(key);
  const key = String(req.ip || "unknown");
  const bucket = attempts.get(key) || { count: 0, until: now + 900000 };
  bucket.count += 1;
  attempts.set(key, bucket);
  if (bucket.count > 5) return res.status(429).json({ ok: false, message: "Muitas tentativas. Tente mais tarde." });
  try {
    const email = String(req.body?.email || "").trim().toLowerCase();
    const password = String(req.body?.password || "");
    const admin = await PlatformAdmin.findById("platform-superadmin").select("+passwordHash");
    const valid = admin && admin.status === "active" && admin.email === email && Buffer.byteLength(password, "utf8") <= 72 && await bcrypt.compare(password, admin.passwordHash);
    if (admin) await PlatformAdmin.updateOne({ _id: admin._id }, { $push: { audit: { $each: [{ action: valid ? "login_success" : "login_failure", at: new Date() }], $slice: -1000 } } });
    if (!valid) return res.status(401).json({ ok: false, message: "Credenciais inválidas." });
    attempts.delete(key);
    const token = jwt.sign({ sub: admin._id, scope: "platform", role: "superadmin" }, jwtSecret, { algorithm: "HS256", audience: "nexora-platform", issuer: "nexora-associacoes", expiresIn: "1h" });
    return res.json({ ok: true, token, role: "superadmin" });
  } catch (_) { return res.status(503).json({ ok: false, message: "Acesso de plataforma indisponível." }); }
});
module.exports = router;
