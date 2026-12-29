// Rohost UI server — Node built-ins only, zero npm dependencies.
//
// Serves the static frontend in ./public and proxies /api/* (including
// the SSE chat stream) to the Python backend, which keeps all agent
// logic. Run it directly with `node ui/server.mjs`, or let
// `rohost ui` start backend + this server together.
//
// Env: PORT (default 8765), HOST (default 127.0.0.1),
//      ROHOST_BACKEND (default http://127.0.0.1:8766)
import http from 'node:http';
import { readFile } from 'node:fs/promises';
import { extname, join, normalize } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = fileURLToPath(new URL('.', import.meta.url));
const publicDir = join(here, 'public');
const args = process.argv.slice(2);
const portArg = args.indexOf('--port');
const PORT = Number(process.env.PORT
  || (portArg >= 0 ? args[portArg + 1] : 8765));
const HOST = process.env.HOST || '127.0.0.1';
const BACKEND = new URL(process.env.ROHOST_BACKEND
  || 'http://127.0.0.1:8766');

const TYPES = {
  '.html': 'text/html; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.mjs': 'text/javascript; charset=utf-8',
  '.svg': 'image/svg+xml',
  '.png': 'image/png',
  '.ico': 'image/x-icon',
  '.json': 'application/json; charset=utf-8',
};

function stamp() {
  return new Date().toTimeString().slice(0, 8);
}
function log(msg) {
  console.log(`[${stamp()}] ui       ${msg}`);
}
// Never let the browser cache the page or API replies: after an
// update, a cached page looks exactly like "the update did nothing".
function noCache(res) {
  res.setHeader('X-Content-Type-Options', 'nosniff');
  res.setHeader('X-Frame-Options', 'DENY');
  res.setHeader('Referrer-Policy', 'no-referrer');
  res.setHeader('Cache-Control',
    'no-store, no-cache, must-revalidate, max-age=0');
  res.setHeader('Pragma', 'no-cache');
  res.setHeader('Expires', '0');
}

async function serveStatic(req, res, pathname) {
  const rel = pathname === '/' ? 'index.html'
    : normalize(pathname).replace(/^[/\\]+/, '');
  const file = join(publicDir, rel);
  if (file !== publicDir && !file.startsWith(publicDir + '/')
      && !file.startsWith(publicDir + '\\')) {
    res.writeHead(403); res.end('forbidden'); return;
  }
  try {
    const body = await readFile(file);
    noCache(res);
    res.writeHead(200, {
      'Content-Type': TYPES[extname(file)] || 'application/octet-stream',
      'Content-Length': body.length,
    });
    res.end(req.method === 'HEAD' ? undefined : body);
    log(`${req.method} ${pathname} -> 200`);
  } catch {
    // SPA-style fallback: unknown paths get the app shell.
    try {
      const body = await readFile(join(publicDir, 'index.html'));
      noCache(res);
      res.writeHead(200, { 'Content-Type': TYPES['.html'] });
      res.end(body);
      log(`${req.method} ${pathname} -> 200 (app shell)`);
    } catch {
      res.writeHead(500); res.end('ui files missing');
    }
  }
}

function proxy(req, res) {
  const target = new URL(req.url, BACKEND);
  const upstream = http.request({
    hostname: target.hostname,
    port: target.port,
    path: target.pathname + target.search,
    method: req.method,
    headers: { ...req.headers, host: target.host },
  }, (up) => {
    noCache(res);
    // Pass status + headers through untouched; piping streams SSE
    // events to the browser as the backend produces them.
    res.writeHead(up.statusCode, up.headers);
    if (typeof res.flushHeaders === 'function') res.flushHeaders();
    up.pipe(res);
    up.on('end', () => log(`${req.method} ${req.url.split('?')[0]}`
      + ` -> ${up.statusCode}`));
  });
  upstream.on('error', (err) => {
    log(`backend unreachable for ${req.url.split('?')[0]}: ${err.code || err.message}`);
    if (!res.headersSent) {
      noCache(res);
      res.writeHead(502, { 'Content-Type': 'application/json; charset=utf-8' });
      res.end(JSON.stringify({
        error: 'Rohost backend is not reachable. Start everything '
          + 'with `rohost ui` (it runs the Python backend + this UI).',
      }));
    } else {
      res.end();
    }
  });
  res.on('close', () => { if (!res.writableEnded) upstream.destroy(); });
  req.pipe(upstream);
}

const server = http.createServer((req, res) => {
  const { pathname } = new URL(req.url, `http://${HOST}:${PORT}`);
  if (pathname === '/healthz') {
    noCache(res);
    res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8' });
    res.end(JSON.stringify({ ok: true, ui: 'node', backend: BACKEND.origin }));
    return;
  }
  if (pathname.startsWith('/api/')) proxy(req, res);
  else serveStatic(req, res, pathname);
});

server.on('error', (err) => {
  if (err.code === 'EADDRINUSE') {
    log(`ERROR: port ${PORT} is already in use — probably an older `
      + '`rohost ui` still running in another terminal. Stop it '
      + '(Ctrl-C there), then start again. Your browser is still '
      + 'showing that older server.');
  } else {
    log(`ERROR: ${err.message}`);
  }
  process.exit(1);
});

server.listen(PORT, HOST, () => {
  log(`Rohost UI (Node): http://${HOST}:${PORT} (local only, Ctrl-C to stop)`);
  log(`proxying /api/* -> ${BACKEND.origin} (Python backend)`);
});
