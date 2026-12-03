// Capabilities are disabled unless explicitly enabled; unknown values fail closed.
function enabled(name) { return process.env[name] === "true"; }
function requireCapability(name) {
  if (!enabled(name)) {
    const error = new Error(`Capacidade desabilitada: ${name}`);
    error.statusCode = 503;
    throw error;
  }
}
module.exports = { enabled, requireCapability };
