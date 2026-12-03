const mongoose = require("mongoose");
const schema = new mongoose.Schema({
  actor: { type: String, required: true },
  action: { type: String, required: true },
  method: String,
  path: String,
  targetId: String,
  at: { type: Date, default: Date.now, index: true }
}, { versionKey: false });
module.exports = mongoose.model("PlatformAudit", schema);
