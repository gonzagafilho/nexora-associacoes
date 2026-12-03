const express = require("express");
const bcrypt = require("bcryptjs");
const jwt = require("jsonwebtoken");
const { jwtSecret } = require("../../config/env");
const User = require("../../models/User");
const Tenant = require("../../models/Tenant");
const loginLimit = require("../../services/auth/loginLimit");
const auth = require("../../middlewares/auth");

const router = express.Router();

router.post("/login", async (req, res) => {
  try {
    if (!await loginLimit.consume("association", req.ip || "unknown")) return res.status(429).json({ ok: false, message: "Muitas tentativas. Tente mais tarde." });
    const { email, password, associationSlug } = req.body || {};

    if (!email || !password) {
      return res.status(400).json({ ok: false, message: "E-mail e senha são obrigatórios." });
    }

    const filter = {
      email: String(email).trim().toLowerCase(),
      status: "active"
    };
    if (associationSlug) {
      const association = await Tenant.findOne({ slug: String(associationSlug).trim().toLowerCase(), status: "active" }).select("_id").lean();
      if (!association) return res.status(401).json({ ok: false, message: "Credenciais inválidas." });
      filter.tenantId = association._id;
    }
    const matches = await User.find(filter).select("+passwordHash").limit(2);
    if (matches.length > 1) return res.status(409).json({ ok: false, message: "Informe o identificador da associação para entrar." });
    const user = matches[0];

    if (!user) {
      return res.status(401).json({ ok: false, message: "Credenciais inválidas." });
    }

    const validPassword = await bcrypt.compare(password, user.passwordHash);

    if (!validPassword) {
      return res.status(401).json({ ok: false, message: "Credenciais inválidas." });
    }

    const tenant = await Tenant.findById(user.tenantId);

    if (!tenant || tenant.status !== "active") {
      return res.status(403).json({ ok: false, message: "Associação inativa ou bloqueada." });
    }

    const token = jwt.sign(
      { sub: String(user._id), tenantId: String(user.tenantId), role: user.role, email: user.email, sv: user.sessionVersion || 0 },
      jwtSecret,
      { expiresIn: "12h" }
    );

    return res.json({
      ok: true,
      token,
      user: {
        id: user._id,
        name: user.name,
        email: user.email,
        role: user.role
      },
      tenant: {
        id: tenant._id,
        name: tenant.name,
        status: tenant.status,
        businessType: tenant.businessType || "association",
        enabledModules: Array.isArray(tenant.enabledModules) ? tenant.enabledModules : []
      }
    });
  } catch (error) {
    console.error("[auth.login]", error);
    return res.status(500).json({ ok: false, message: "Erro interno no login." });
  }
});

router.post("/logout", auth, async (req, res) => {
  try {
    const result = await User.updateOne({ _id: req.user.id, tenantId: req.user.tenantId, status: "active" }, { $inc: { sessionVersion: 1 } });
    if (result.matchedCount !== 1) return res.status(401).json({ ok: false, message: "Sessão inválida." });
    return res.json({ ok: true });
  } catch (_) { return res.status(503).json({ ok: false, message: "Não foi possível revogar a sessão." }); }
});

module.exports = router;
