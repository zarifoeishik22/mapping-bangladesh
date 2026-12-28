# Switching on sign-in

Sign-in is connected but not required yet (`lock: false` in `web/config.js`): the map maker is open to everyone, and sign-in shows only at
`https://zarifoeishik22.github.io/mapping-bangladesh/make/?signin`. Looking at the map never needs an account.

The site is static files, so accounts are kept by [Supabase](https://supabase.com) (the free plan is enough to start). People sign in with
Google. The site stores no passwords.

## 1. Supabase: the project

| Step | Where | What |
|---|---|---|
| 1 | supabase.com → New project | Any name. Region: Singapore or Mumbai |
| 2 | Authentication → URL Configuration → Site URL | `https://zarifoeishik22.github.io/mapping-bangladesh/` |
| 3 | same page → Redirect URLs | `https://zarifoeishik22.github.io/mapping-bangladesh/**` |
| 4 | Project settings → API keys | Copy the project URL and the **publishable** key (older projects call it `anon`) |

## 2. Google: the sign-in button

| Step | Where in console.cloud.google.com | What |
|---|---|---|
| 1 | New project | Any name |
| 2 | Google Auth Platform → Branding, Audience | App name "Mapping Bangladesh", your email. Audience: **External** |
| 3 | Audience → Publish app | Without this only test users you list by hand can sign in |
| 4 | Clients → Create client → Web application | JavaScript origin: `https://zarifoeishik22.github.io`. Redirect URI: `https://YOUR-PROJECT.supabase.co/auth/v1/callback` |
| 5 | Supabase → Authentication → Providers → Google | Switch on, paste the client ID and client secret, save |

The client secret goes into Supabase only. It never goes into this repository.

## 3. This site

Put the project URL and publishable key into `web/config.js` and publish the site again. `scripts/check_key.py` stops the build if a secret key
was pasted by mistake.

| `web/config.js` | What visitors get |
|---|---|
| URL and key empty | No sign-in at all |
| `lock: false` | Nothing changes for them. Sign-in can be tried at `make/?signin` |
| `lock: true` | Making and exporting maps needs an account. **Publish the Google app first (2.3)**, or only its test users get in |

## Good to know about the free plan

- **Emailed links stay off** (`email: false`). Supabase's built-in mail server only writes to members of the project's own team, about 2 emails an
  hour. To offer them, connect a mail service under Authentication → Emails → SMTP Settings, then set `email: true`.
- **A project nobody uses for a week is paused** until it is resumed in the Supabase dashboard. The map keeps working; the map maker says that
  sign-in is not answering.
- Up to 50,000 people can sign in per month.
- If the address of the site changes, change it in 1.2, 1.3 and 2.4.

Never put a secret or `service_role` key in `web/config.js`: that file is public.

## What sign-in does and does not protect

- It locks the map maker (cutting, drawing, exporting) for ordinary visitors.
- It does not hide the data. Anything a browser can show, a technical person can copy: the map tiles and area files are public files. The same is true of openstreetmap.org.
- If exports ever need to be truly locked, for example when they are sold, the map must be drawn on a server that checks the account first. That also means moving off GitHub Pages, whose rules do not allow running an online business on it.
