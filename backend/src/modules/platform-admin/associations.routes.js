const express = require("express");
const bcrypt = require("bcryptjs");
const mongoose = require("mongoose");
const platformAuth = require("../../middlewares/platformAuth");
const Tenant = require("../../models/Tenant");
const User = require("../../models/User");
const TenantBranding = require("../../models/TenantBranding");
const router = express.Router();
const MODULES = new Set(["core", "financial", "associates", "memberbilling", "protocols", "projects", "assets"]);
function validateAssociation(body, partial = false) {
  const result = {};
  if (!partial || body.name !== undefined) {
    if (typeof body.name !== "string" || !body.name.trim() || body.name.length > 160) throw Error("Nome inválido.");
    result.name = body.name.trim();
  }
  if (!partial || body.slug !== undefined) {
    if (typeof body.slug !== "string" || !/^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(body.slug) || body.slug.length > 60) throw Error("Identificador inválido.");
    result.slug = body.slug;
  }
  if (!partial || body.enabledModules !== undefined) {
    if (!Array.isArray(body.enabledModules) || !body.enabledModules.includes("core") || body.enabledModules.some(m => !MODULES.has(m))) throw Error("Módulos inválidos.");
    result.enabledModules = [...new Set(body.enabledModules)];
  }
  if (body.status !== undefined) {
    if (!["active", "inactive"].includes(body.status)) throw Error("Status inválido.");
    result.status = body.status;
  }
  return result;
}
function failure(res, error) {
  if (error.code === 11000) return res.status(409).json({ ok: false, message: "Identificador ou usuário já cadastrado." });
  if (error.validation) return res.status(400).json({ ok: false, message: error.message });
  return res.status(503).json({ ok: false, message: "Operação indisponível." });
}
router.use(platformAuth);
router.get("/associations", async (_req, res) => {
  try { return res.json({ ok: true, associations: await Tenant.find().select("name slug status enabledModules").sort({ name: 1 }).limit(500).lean() }); }
  catch (e) { return failure(res, e); }
});
router.post("/associations", async (req, res) => {
  let data; try { data = validateAssociation(req.body || {}); } catch (e) { e.validation = true; return failure(res, e); }
  try { const tenant = await Tenant.create({ ...data, businessType: "association" }); return res.status(201).json({ ok: true, association: tenant }); }
  catch (e) { return failure(res, e); }
});
router.put("/associations/:id", async (req, res) => {
  if (!mongoose.isValidObjectId(req.params.id)) return res.status(400).json({ ok: false, message: "Associação inválida." });
  let data; try { data = validateAssociation(req.body || {}, true); } catch (e) { e.validation = true; return failure(res, e); }
  try { const tenant = await Tenant.findByIdAndUpdate(req.params.id, { $set: data }, { new: true, runValidators: true }); return tenant ? res.json({ ok: true, association: tenant }) : res.status(404).json({ ok: false, message: "Associação não encontrada." }); }
  catch (e) { return failure(res, e); }
});
router.post("/associations/:id/admin", async (req, res) => {
  const { name, email, password } = req.body || {};
  if (!mongoose.isValidObjectId(req.params.id) || typeof name !== "string" || !name.trim() || typeof email !== "string" || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim()) || typeof password !== "string" || Buffer.byteLength(password) < 16 || Buffer.byteLength(password) > 72) return res.status(400).json({ ok: false, message: "Dados ou senha inválidos." });
  try {
    const tenant = await Tenant.findById(req.params.id).lean();
    if (!tenant) return res.status(404).json({ ok: false, message: "Associação não encontrada." });
    const user = await User.create({ tenantId: tenant._id, name: name.trim(), email: email.trim().toLowerCase(), passwordHash: await bcrypt.hash(password, 12), role: "admin" });
    return res.status(201).json({ ok: true, user: { id: user._id, name: user.name, email: user.email, role: user.role } });
  } catch (e) { return failure(res, e); }
});
router.get("/associations/:id/admins", async (req, res) => {
  if (!mongoose.isValidObjectId(req.params.id)) return res.status(400).json({ ok: false, message: "Associação inválida." });
  try { const users = await User.find({ tenantId: req.params.id, role: { $in: ["owner", "admin"] } }).select("name email role status").lean(); return res.json({ ok: true, users }); }
  catch (e) { return failure(res, e); }
});
router.patch("/associations/:id/admin/:userId", async (req, res) => {
  const { status } = req.body || {};
  if (!mongoose.isValidObjectId(req.params.id) || !mongoose.isValidObjectId(req.params.userId) || !["active", "inactive"].includes(status)) return res.status(400).json({ ok: false, message: "Dados inválidos." });
  try {
    const result = await User.updateOne({ _id: req.params.userId, tenantId: req.params.id, role: { $in: ["admin", "owner"] } }, { $set: { status }, $inc: { sessionVersion: 1 } });
    return result.matchedCount === 1 ? res.json({ ok: true }) : res.status(404).json({ ok: false, message: "Administrador não encontrado." });
  } catch (e) { return failure(res, e); }
});
router.post("/associations/:id/admin/:userId/reset-password", async (req, res) => {
  const password = req.body?.password;
  if (!mongoose.isValidObjectId(req.params.id) || !mongoose.isValidObjectId(req.params.userId) || typeof password !== "string" || Buffer.byteLength(password) < 16 || Buffer.byteLength(password) > 72) return res.status(400).json({ ok: false, message: "Dados ou senha inválidos." });
  try {
    const result = await User.updateOne({ _id: req.params.userId, tenantId: req.params.id, role: { $in: ["admin", "owner"] }, status: "active" }, { $set: { passwordHash: await bcrypt.hash(password, 12) }, $inc: { sessionVersion: 1 } });
    return result.matchedCount === 1 ? res.json({ ok: true }) : res.status(404).json({ ok: false, message: "Administrador não encontrado." });
  } catch (e) { return failure(res, e); }
});
router.put("/associations/:id/branding", async (req, res) => {
  const { primaryColor, secondaryColor } = req.body || {};
  if (!mongoose.isValidObjectId(req.params.id) || !/^#[a-f0-9]{6}$/i.test(primaryColor || "") || !/^#[a-f0-9]{6}$/i.test(secondaryColor || "")) return res.status(400).json({ ok: false, message: "Identidade inválida." });
  try {
    if (!await Tenant.exists({ _id: req.params.id })) return res.status(404).json({ ok: false, message: "Associação não encontrada." });
    await TenantBranding.findOneAndUpdate({ tenantId: req.params.id }, { $set: { primaryColor, secondaryColor }, $setOnInsert: { tenantId: req.params.id } }, { upsert: true, runValidators: true });
    return res.json({ ok: true });
  } catch (e) { return failure(res, e); }
});
module.exports = router;
module.exports.validateAssociation = validateAssociation;
