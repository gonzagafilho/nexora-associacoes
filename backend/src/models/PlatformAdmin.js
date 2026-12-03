const mongoose = require("mongoose");
const platformAdminSchema = new mongoose.Schema({
  _id: { type: String, default: "platform-superadmin", immutable: true },
  email: { type: String, required: true, lowercase: true, trim: true },
  passwordHash: { type: String, required: true, select: false },
  status: { type: String, enum: ["active", "inactive"], default: "active" },
  sessionVersion: { type: Number, default: 0, min: 0 },
  audit: [{ action: { type: String, required: true }, method: String, path: String, at: { type: Date, default: Date.now } }]
}, { timestamps: true });
module.exports = mongoose.model("PlatformAdmin", platformAdminSchema);
