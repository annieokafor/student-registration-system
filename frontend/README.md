# Roll Call frontend

Plain HTML, CSS and JavaScript (ES modules). There is no build step, no npm and no framework. FastAPI serves
this folder at `/app/` with `StaticFiles`, and `/` redirects there.

## Open it

```
python -m uvicorn main:app --reload
```

Then go to <http://127.0.0.1:8000/app/>.

Emails use the `log` backend, so nothing is really sent. Each email, verification link included, is printed
in the terminal running the server. Open that link to verify the account. Links point at `PUBLIC_BASE_URL`
(default `http://localhost:8000`), so if you run on another port, set `PUBLIC_BASE_URL` in `.env` to match.

To try the staff desk, create an admin with `python -m create_admin --email you@example.com`.

## Layout

| Path | What it is |
| --- | --- |
| `index.html` | The single page: header, settings popover, `<main>` where pages render |
| `js/boot.js` | Applies the saved background before first paint (a file, because the CSP forbids inline scripts) |
| `js/main.js` | Hash router (`#/courses` and so on), page transitions, nav, settings, session events |
| `js/api.js` | **`API_BASE`**, the one place the API's location is set, plus the `fetch` wrapper and friendly 422 messages |
| `js/session.js` | The login token in `sessionStorage`, its expiry, and who is logged in |
| `js/dom.js` | `html` tagged template (escapes every value), icons, small helpers |
| `js/ui.js` | Shared UI: error messages, form errors, 429 countdown lock, tickets, skeletons, empty states, filtering |
| `js/pages/*.js` | One module per page |
| `assets/theme.css` | The "Ink & Stamp" design tokens and components (from the approved preview) |
| `assets/backgrounds.*` | The four backgrounds: Paper grain (default), Marigold mesh, Campus quilt and Night study (dark) |
| `assets/app.css` | App layout and page styles |
| `assets/motion.js` | Count-ups, staggered entrances, page swaps, toasts, confetti (all respect reduced motion) |
| `vendor/fonts/` | Self-hosted fonts (OFL), so no request leaves the site |
| `preview.html` | The Phase 1 style preview, kept as a design reference |

## Security trade-offs of the token in sessionStorage

The access token (a JWT, valid for `ACCESS_TOKEN_EXPIRE_MINUTES`, 30 by default) lives in `sessionStorage`
and is sent as `Authorization: Bearer …`.

**What this gives you**

- **No CSRF.** The browser never attaches the token by itself, the way it does with cookies, so another site
  can't make requests as the user. The API uses no cookies (`fetch` is called with `credentials: "omit"`).
- **Short-lived and per-tab.** The token disappears when the tab closes and isn't shared with other tabs. It
  expires after 30 minutes: the app logs out at expiry, and any 401 from the API clears the session and sends
  you to log in, coming back to the same page afterwards.

**What it costs**

- **JavaScript on the page can read it.** If an attacker ever got script running on the page (XSS), they
  could copy the token and use it until it expires. An `HttpOnly` cookie can't be read by script, but brings
  back CSRF, which then needs its own defences.
- **Logging out doesn't revoke the token.** The server keeps no list of tokens, so a copied token stays valid
  until it expires. The 30-minute lifetime is what limits this.
- **One login per tab.** Opening the app in a new tab means logging in again.

**How the XSS risk is kept down**

- A strict Content-Security-Policy on everything under `/app/`: `script-src 'self'` (no inline scripts, no
  `eval`, no other origins), `style-src 'self'`, `connect-src 'self'` (the token can only be sent back to
  this API), `object-src 'none'`, `base-uri 'self'`, `frame-ancestors 'none'`. Tests check that `index.html`
  has no inline scripts, styles or `on…=` handlers.
- Everything from the API is inserted through the `html` template, which escapes it. `innerHTML` only ever
  receives markup this code wrote.
- No third-party scripts, fonts or CDNs: the only code that runs is in this folder.
- `Referrer-Policy: no-referrer` and `X-Frame-Options: DENY` are sent too.

**Verification tokens** arrive in the link after the `#` (`/app/#/verify?token=…`). Browsers never send that
part to any server, so the token stays out of access logs, proxies and `Referer` headers. The verify page
removes it from the address bar and history as soon as it reads it.

**Profile photos** are fetched with the Bearer token and shown from a `blob:` URL. The API marks them
`Cache-Control: private, no-store`, so browsers and proxies don't keep copies.

If XSS risk ever outweighs the CSRF work, the usual next step is an `HttpOnly; Secure; SameSite=Strict`
session cookie with CSRF tokens, or short access tokens plus a refresh token in such a cookie.
