import fs from "node:fs";
import path from "node:path";
import crypto from "node:crypto";

const root = process.cwd();
const dist = path.join(root, "dist");
fs.rmSync(dist, { recursive: true, force: true });
fs.mkdirSync(path.join(dist, "assets"), { recursive: true });
fs.copyFileSync(path.join(root, "index.html"), path.join(dist, "index.html"));
fs.copyFileSync(path.join(root, "platform.html"), path.join(dist, "platform.html"));
fs.copyFileSync(path.join(root, "src", "app.js"), path.join(dist, "assets", "app.js"));
fs.copyFileSync(path.join(root, "src", "platform.js"), path.join(dist, "assets", "platform.js"));
fs.copyFileSync(path.join(root, "src", "styles.css"), path.join(dist, "assets", "styles.css"));
fs.copyFileSync(path.join(root, "src", "branding-extra.css"), path.join(dist, "assets", "branding-extra.css"));
fs.copyFileSync(path.join(root, "src", "lib", "api.js"), path.join(dist, "assets", "api.js"));
fs.cpSync(path.join(root, "public"), dist, { recursive: true });
const hash = (file) => crypto.createHash("sha256").update(fs.readFileSync(path.join(dist, file))).digest("hex").slice(0, 16);
const apiVersion = hash("assets/api.js");
const appPath = path.join(dist, "assets/app.js");
fs.writeFileSync(appPath, fs.readFileSync(appPath, "utf8").replace('from "./api.js"', `from "./api.js?v=${apiVersion}"`));
const platformPath = path.join(dist, "assets/platform.js");
fs.writeFileSync(platformPath, fs.readFileSync(platformPath, "utf8").replace('from "./api.js"', `from "./api.js?v=${apiVersion}"`));
const htmlPath = path.join(dist, "index.html");
let html = fs.readFileSync(htmlPath, "utf8");
for (const file of ["styles.css", "branding-extra.css", "app.js"]) {
  html = html.replace(`/admin/assets/${file}`, `/admin/assets/${file}?v=${hash(`assets/${file}`)}`);
}
fs.writeFileSync(htmlPath, html);
const platformHtmlPath = path.join(dist, "platform.html");
let platformHtml = fs.readFileSync(platformHtmlPath, "utf8");
for (const file of ["styles.css", "platform.js"]) platformHtml = platformHtml.replace(`/admin/assets/${file}`, `/admin/assets/${file}?v=${hash(`assets/${file}`)}`);
fs.writeFileSync(platformHtmlPath, platformHtml);
console.log("NEXORA Admin build concluído em dist/");
