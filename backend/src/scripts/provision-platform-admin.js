const readline = require("readline");
const { Writable } = require("stream");
const bcrypt = require("bcryptjs");
const mongoose = require("mongoose");
const { connectDatabase } = require("../config/database");
const PlatformAdmin = require("../models/PlatformAdmin");

function validatePassword(password) {
  if (typeof password !== "string" || Buffer.byteLength(password, "utf8") < 16 || Buffer.byteLength(password, "utf8") > 72) throw new Error("A senha deve ter entre 16 e 72 bytes UTF-8.");
}

async function provision({ email, password }) {
  validatePassword(password);
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(String(email || ""))) throw new Error("E-mail inválido.");
  const passwordHash = await bcrypt.hash(password, 12);
  await PlatformAdmin.create({ _id: "platform-superadmin", email: email.trim().toLowerCase(), passwordHash, audit: [{ action: "provisioned" }] });
}

async function prompt(question, secret = false) {
  process.stdout.write(question);
  const output = secret ? new Writable({ write(_chunk, _enc, callback) { callback(); } }) : process.stdout;
  const rl = readline.createInterface({ input: process.stdin, output, terminal: true });
  try { return await new Promise(resolve => rl.question("", resolve)); }
  finally { rl.close(); if (secret) process.stdout.write("\n"); }
}

async function main() {
  if (process.env.NEXORA_PROVISION_CONFIRM !== "FIRST_PLATFORM_ADMIN" || !process.stdin.isTTY || !process.stdout.isTTY) throw new Error("Exige confirmação explícita e terminal interativo.");
  const email = await prompt("E-mail do SUPERADMIN: ");
  const password = await prompt("Senha: ", true);
  const confirmation = await prompt("Confirme a senha: ", true);
  if (password !== confirmation) throw new Error("As senhas não coincidem.");
  validatePassword(password);
  await connectDatabase();
  try { await provision({ email, password }); console.log("SUPERADMIN provisionado."); }
  finally { await mongoose.disconnect(); }
}
if (require.main === module) main().catch(error => { console.error(error.code === 11000 ? "SUPERADMIN já existe." : error.message); process.exitCode = 1; });
module.exports = { validatePassword, provision, prompt };
