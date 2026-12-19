// newsreel auth broker: a Cloudflare Worker that does one thing. Meta (Facebook, Instagram) and Threads require the
// app secret to trade a sign-in code for a token, and a secret must never ship inside a desktop app. The app sends the
// code here; this Worker adds the secret (kept only as a Worker secret), makes the trade, turns the short token into a
// long-lived one and returns it. It stores nothing and logs no token.
//
// POST /token/meta     form: code, redirect_uri, client_id   -> {access_token, expires_in}
// POST /token/threads  form: code, redirect_uri, client_id   -> {access_token, expires_in, user_id}
// POST /token/youtube  form: code, code_verifier, redirect_uri, client_id -> Google's answer (access_token,
//                      expires_in, refresh_token, scope). Also at /token/google.
// POST /refresh/youtube form: refresh_token, client_id      -> {access_token, expires_in, scope}. Also /refresh/google.
// POST /token/tiktok   form: code, code_verifier, redirect_uri, client_key -> TikTok's answer (access_token,
//                      expires_in, open_id, refresh_token, refresh_expires_in, scope).
// POST /refresh/tiktok form: refresh_token, client_key     -> the same fields, renewed.
// GET  /               -> {ok: true}
//
// Secrets (wrangler secret put ...): META_APP_SECRET, THREADS_APP_SECRET, GOOGLE_CLIENT_SECRET, TIKTOK_CLIENT_SECRET.
// Public values (wrangler.toml [vars] or the dashboard): META_APP_ID, THREADS_APP_ID, REDIRECT_URI, GOOGLE_CLIENT_ID,
// TIKTOK_CLIENT_KEY, and optionally GOOGLE_REDIRECT_URI / TIKTOK_REDIRECT_URI (default http://127.0.0.1:8765/callback,
// the app's own loopback). Google's Desktop client takes any loopback port, so without GOOGLE_REDIRECT_URI the Google
// routes accept http://127.0.0.1:<port>/callback: the app signs in on a free port of its own choosing.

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

const GOOGLE_TOKEN = 'https://oauth2.googleapis.com/token';
const LOOPBACK = 'http://127.0.0.1:8765/callback';

function googleError(r) {
  return json({ error: r.error_description || r.error || 'google_refused' }, 400);
}

async function google(form, env) {
  const r = await call(GOOGLE_TOKEN, {
    method: 'POST',
    body: new URLSearchParams({
      grant_type: 'authorization_code', code: form.get('code'), code_verifier: form.get('code_verifier') || '',
      redirect_uri: form.get('redirect_uri'), client_id: env.GOOGLE_CLIENT_ID, client_secret: env.GOOGLE_CLIENT_SECRET,
    }),
  });
  if (!r.access_token) return googleError(r);
  return json({ access_token: r.access_token, expires_in: r.expires_in, refresh_token: r.refresh_token, scope: r.scope });
}

async function googleRefresh(form, env) {
  const r = await call(GOOGLE_TOKEN, {
    method: 'POST',
    body: new URLSearchParams({
      grant_type: 'refresh_token', refresh_token: form.get('refresh_token'),
      client_id: env.GOOGLE_CLIENT_ID, client_secret: env.GOOGLE_CLIENT_SECRET,
    }),
  });
  if (!r.access_token) return googleError(r);
  return json({ access_token: r.access_token, expires_in: r.expires_in, scope: r.scope });
}

const TIKTOK_TOKEN = 'https://open.tiktokapis.com/v2/oauth/token/';

async function tiktokCall(fields, env) {
  const r = await call(TIKTOK_TOKEN, {
    method: 'POST',
    headers: { 'content-type': 'application/x-www-form-urlencoded' },
    body: new URLSearchParams({ client_key: env.TIKTOK_CLIENT_KEY, client_secret: env.TIKTOK_CLIENT_SECRET, ...fields }),
  });
  if (!r.access_token) return json({ error: r.error_description || r.error || 'tiktok_refused' }, 400);
  const keep = ['access_token', 'expires_in', 'open_id', 'refresh_token', 'refresh_expires_in', 'scope'];
  return json(Object.fromEntries(keep.filter((k) => r[k] !== undefined).map((k) => [k, r[k]])));
}

function tiktok(form, env) {
  return tiktokCall({ grant_type: 'authorization_code', code: form.get('code'), redirect_uri: form.get('redirect_uri'),
    code_verifier: form.get('code_verifier') || '' }, env);
}

function tiktokRefresh(form, env) {
  return tiktokCall({ grant_type: 'refresh_token', refresh_token: form.get('refresh_token') }, env);
}

const ANY_LOOPBACK = /^http:\/\/127\.0\.0\.1:\d{2,5}\/callback$/;
const googleRoute = {
  handler: google, id: (env) => env.GOOGLE_CLIENT_ID, redirect: (env) => env.GOOGLE_REDIRECT_URI || LOOPBACK,
  allows: (env, uri) => (env.GOOGLE_REDIRECT_URI ? uri === env.GOOGLE_REDIRECT_URI : ANY_LOOPBACK.test(uri || '')),
};
const ROUTES = {
  meta: { handler: meta, id: (env) => env.META_APP_ID, redirect: (env) => env.REDIRECT_URI },
  threads: { handler: threads, id: (env) => env.THREADS_APP_ID, redirect: (env) => env.REDIRECT_URI },
  youtube: googleRoute,
  google: googleRoute,
  tiktok: { handler: tiktok, id: (env) => env.TIKTOK_CLIENT_KEY, redirect: (env) => env.TIKTOK_REDIRECT_URI || LOOPBACK, idName: 'client_key' },
};

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (request.method === 'GET' && url.pathname === '/') return json({ ok: true, service: 'newsreel auth broker' });
    if (request.method !== 'POST') return json({ error: 'not_found' }, 404);
    const refresh = url.pathname.match(/^\/refresh\/(youtube|google|tiktok)$/);
    const m = url.pathname.match(/^\/token\/(meta|threads|youtube|google|tiktok)$/);
    if (!m && !refresh) return json({ error: 'not_found' }, 404);
    const form = await request.formData().catch(() => null);
    if (!form) return json({ error: 'bad_form' }, 400);
    if (refresh) {
      if (!form.get('refresh_token')) return json({ error: 'missing_refresh_token' }, 400);
      if (!(refresh[1] === 'tiktok' ? env.TIKTOK_CLIENT_KEY : env.GOOGLE_CLIENT_ID)) return json({ error: 'not_configured' }, 503);
      if (refresh[1] === 'tiktok') {
        if (form.get('client_key') && form.get('client_key') !== env.TIKTOK_CLIENT_KEY) return json({ error: 'client_key_not_allowed' }, 400);
        return tiktokRefresh(form, env);
      }
      if (form.get('client_id') && form.get('client_id') !== env.GOOGLE_CLIENT_ID) return json({ error: 'client_id_not_allowed' }, 400);
      return googleRefresh(form, env);
    }
    const route = ROUTES[m[1]];
    if (!route.id(env)) return json({ error: 'not_configured' }, 503);  // never send an empty app id with the secret
    if (!form.get('code')) return json({ error: 'missing_code' }, 400);
    // Only the project's own app and its own answer page: this Worker is no general-purpose secret oracle.
    const uri = form.get('redirect_uri');
    if (!(route.allows ? route.allows(env, uri) : uri === route.redirect(env))) return json({ error: 'redirect_uri_not_allowed' }, 400);
    const idName = route.idName || 'client_id';
    if (form.get(idName) && form.get(idName) !== route.id(env)) return json({ error: `${idName}_not_allowed` }, 400);
    return route.handler(form, env);
  },
};
