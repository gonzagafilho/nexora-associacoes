require("dotenv").config();

module.exports = {
  port: Number(process.env.PORT || 3060),
  mongoUri: process.env.MONGO_URI || "",
  jwtSecret: process.env.JWT_SECRET || "dev_secret_change_me",
  appName: process.env.APP_NAME || "Associacao BolePix"
};
