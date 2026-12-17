# newsreel auth broker

Meta (Facebook, Instagram) and Threads only trade a sign-in code for a token with the app secret, and a secret must
never ship inside a desktop app (anything on the user's computer can be extracted). This tiny Cloudflare Worker keeps
the secret and does only that trade, for the project's own app and its own answer page. It stores and logs nothing.
X needs no broker (public PKCE client); a person who prefers can use their own developer app in the app's advanced options.

Deploy (needs a Cloudflare account and an API token with the "Edit Cloudflare Workers" template):

    cd broker
    npx wrangler deploy
    npx wrangler secret put META_APP_SECRET
    npx wrangler secret put THREADS_APP_SECRET

Then put the Worker's address (https://newsreel-auth.<your-subdomain>.workers.dev) in `broker` of
`newsreel/official_apps.json`. In CI, `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID` are read from the environment.
