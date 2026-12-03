const crypto = require("crypto");
const AuthAttempt = require("../../models/AuthAttempt");
const WINDOW = 15 * 60 * 1000;
const LIMIT = 5;
async function consume(scope, address, now = Date.now()) {
  // One fixed window per IP and scope; no email or address is stored in clear.
  const window = Math.floor(now / WINDOW);
  const id = crypto.createHash("sha256").update(`${scope}:${address}:${window}`).digest("hex");
  const result = await AuthAttempt.findOneAndUpdate(
    { _id: id },
    { $inc: { count: 1 }, $setOnInsert: { expiresAt: new Date((window + 2) * WINDOW) } },
    { upsert: true, new: true, setDefaultsOnInsert: true }
  ).lean();
  return result.count <= LIMIT;
}
module.exports = { consume };
