// newsreel auth broker: a Cloudflare Worker that does one thing. Meta (Facebook, Instagram) and Threads require the
// app secret to trade a sign-in code for a token, and a secret must never ship inside a desktop app. The app sends the
// code here; this Worker adds the secret (kept only as a Worker secret), makes the trade, turns the short token into a
// long-lived one and returns it. It stores nothing and logs no token.
//
// POST /token/meta     form: code, redirect_uri, client_id   -> {access_token, expires_in}
// POST /token/threads  form: code, redirect_uri, client_id   -> {access_token, expires_in, user_id}
// GET  /               -> {ok: true}
//
// Secrets (wrangler secret put ...): META_APP_SECRET, THREADS_APP_SECRET. Public values are in wrangler.toml.

const GRAPH = 'https://graph.facebook.com/v23.0';

function json(body, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'content-type': 'application/json', 'cache-control': 'no-store' },
  });
}

async function call(url, init) {
  const r = await fetch(url, init);
  let body;
  try { body = await r.json(); } catch { body = { error: `http_${r.status}` }; }
  return body;
}

async function meta(form, env) {
  const short = await call(`${GRAPH}/oauth/access_token?` + new URLSearchParams({
    client_id: env.META_APP_ID, client_secret: env.META_APP_SECRET,
    redirect_uri: form.get('redirect_uri'), code: form.get('code'),
  }));
  if (!short.access_token) return json({ error: short.error?.message || short.error || 'meta_refused' }, 400);
  const long = await call(`${GRAPH}/oauth/access_token?` + new URLSearchParams({
    grant_type: 'fb_exchange_token', client_id: env.META_APP_ID, client_secret: env.META_APP_SECRET,
    fb_exchange_token: short.access_token,
  }));
  const tok = long.access_token ? long : short;
  return json({ access_token: tok.access_token, expires_in: tok.expires_in || 5184000 });
}

async function threads(form, env) {
  const short = await call('https://graph.threads.net/oauth/access_token', {
    method: 'POST',
    body: new URLSearchParams({
      client_id: env.THREADS_APP_ID, client_secret: env.THREADS_APP_SECRET, grant_type: 'authorization_code',
      redirect_uri: form.get('redirect_uri'), code: form.get('code'),
    }),
  });
  if (!short.access_token) return json({ error: short.error_message || short.error?.message || short.error || 'threads_refused' }, 400);
  const long = await call('https://graph.threads.net/access_token?' + new URLSearchParams({
    grant_type: 'th_exchange_token', client_secret: env.THREADS_APP_SECRET, access_token: short.access_token,
  }));
  const tok = long.access_token ? long : short;
  return json({ access_token: tok.access_token, expires_in: tok.expires_in || 3600, user_id: String(short.user_id || '') });
}

const ROUTES = {
  meta: { handler: meta, id: (env) => env.META_APP_ID },
  threads: { handler: threads, id: (env) => env.THREADS_APP_ID },
};

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (request.method === 'GET' && url.pathname === '/') return json({ ok: true, service: 'newsreel auth broker' });
    const m = url.pathname.match(/^\/token\/(meta|threads)$/);
    if (!m || request.method !== 'POST') return json({ error: 'not_found' }, 404);
    const route = ROUTES[m[1]];
    const form = await request.formData().catch(() => null);
    if (!form || !form.get('code')) return json({ error: 'missing_code' }, 400);
    // Only the project's own app and its own answer page: this Worker is no general-purpose secret oracle.
    if (form.get('redirect_uri') !== env.REDIRECT_URI) return json({ error: 'redirect_uri_not_allowed' }, 400);
    if (form.get('client_id') && form.get('client_id') !== route.id(env)) return json({ error: 'client_id_not_allowed' }, 400);
    return route.handler(form, env);
  },
};
