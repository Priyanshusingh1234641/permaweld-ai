// Production Finalization Plan §3.4, Phase 1 — TLS termination for
// next-app (the only thing a browser ever talks to directly; Express and
// FastAPI both already stay loopback-only, see next.config.ts's
// EXPRESS_ORIGIN comment and PRODUCTION_FINALIZATION_PLAN.md §1.7).
//
// Officially-documented Next.js custom-server pattern (confirmed against
// the actually-installed next@16.3.4 docs at
// node_modules/next/dist/docs/01-app/02-guides/custom-server.md, not
// assumed from training data). Plain CommonJS .js, not .ts — next-app has
// no TypeScript runner (ts-node/tsx) as a dependency, and adding one just
// to run this file would be an unnecessary new dependency for a single
// small script.
//
// Additive only: the existing "dev"/"start" scripts (next dev / next
// start) are untouched. This file is reachable only via the new
// "start:tls" script (package.json) and is not used by anything today.
const { createServer: createHttpServer } = require("http");
const { createServer: createHttpsServer } = require("https");
const { readFileSync, existsSync } = require("fs");
const path = require("path");
const next = require("next");

const dev = process.env.NODE_ENV !== "production";
const app = next({ dev, dir: __dirname });
const handle = app.getRequestHandler();

const HTTP_PORT = Number(process.env.PORT) || 3000;
const HTTPS_PORT = Number(process.env.HTTPS_PORT) || 3443;
const TLS_KEY_PATH = process.env.TLS_KEY_PATH || path.join(__dirname, "certs", "permaweld-server.key");
const TLS_CERT_PATH = process.env.TLS_CERT_PATH || path.join(__dirname, "certs", "permaweld-server.crt");

app.prepare().then(() => {
  // HTTP listener — same behavior as today's "next start", kept during
  // Phase 1/2 so nothing currently working is touched.
  createHttpServer((req, res) => handle(req, res)).listen(HTTP_PORT, () => {
    console.log(`> HTTP  listening on http://localhost:${HTTP_PORT}`);
  });

  // HTTPS listener — additive. Degrades to a clear warning (not a crash)
  // if the cert/key aren't present, so this file is safe to ship even
  // before a cert has been provisioned on a given machine.
  if (existsSync(TLS_KEY_PATH) && existsSync(TLS_CERT_PATH)) {
    const httpsOptions = {
      key: readFileSync(TLS_KEY_PATH),
      cert: readFileSync(TLS_CERT_PATH),
    };
    createHttpsServer(httpsOptions, (req, res) => handle(req, res)).listen(HTTPS_PORT, () => {
      console.log(`> HTTPS listening on https://localhost:${HTTPS_PORT}`);
    });
  } else {
    console.warn(
      `[server] TLS cert/key not found (looked for ${TLS_CERT_PATH} / ${TLS_KEY_PATH}) — ` +
        "HTTPS listener not started; HTTP listener above is still serving normally."
    );
  }
});
