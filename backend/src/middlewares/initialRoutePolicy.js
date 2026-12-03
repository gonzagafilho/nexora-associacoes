// Restricted initial rollout. Other routes remain unavailable regardless of flags.
const id = "[a-fA-F0-9]{24}";
const routes = [
  ["GET", /^\/health\/?$/],
  ["POST", /^\/api\/auth\/(login|logout)\/?$/],
  ["POST", /^\/api\/platform-auth\/(login|logout)\/?$/],
  ["GET", /^\/api\/platform-auth\/me\/?$/],
  ["GET", /^\/api\/platform-admin\/associations\/?$/],
  ["POST", /^\/api\/platform-admin\/associations\/?$/],
  ["PUT", new RegExp(`^/api/platform-admin/associations/${id}/?$`)],
  ["POST", new RegExp(`^/api/platform-admin/associations/${id}/admin/?$`)],
  ["GET", new RegExp(`^/api/platform-admin/associations/${id}/admins/?$`)],
  ["PATCH", new RegExp(`^/api/platform-admin/associations/${id}/admin/${id}/?$`)],
  ["POST", new RegExp(`^/api/platform-admin/associations/${id}/admin/${id}/reset-password/?$`)],
  ["PUT", new RegExp(`^/api/platform-admin/associations/${id}/branding/?$`)],
  ["GET", /^\/api\/me\/?$/],
  ["GET", /^\/api\/dashboard\/?$/],
  ["GET", /^\/api\/associates\/?$/],
  ["POST", /^\/api\/associates\/?$/],
  ["GET", new RegExp(`^/api/associates/${id}/?$`)],
  ["PUT", new RegExp(`^/api/associates/${id}/?$`)],
  ["DELETE", new RegExp(`^/api/associates/${id}/?$`)],
  ["GET", /^\/api\/financial\/(summary|transactions|reports\/monthly)\/?$/]
];
function initialRoutePolicy(req, res, next) {
  if (routes.some(([method, pattern]) => method === req.method && pattern.test(req.path))) return next();
  return res.status(503).json({ ok: false, message: "Rota indisponível na ativação restrita." });
}
module.exports = initialRoutePolicy;
