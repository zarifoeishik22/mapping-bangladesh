# Switching on sign-in

Until this is done, the map maker is open to everyone and says so. Looking at the map never needs an account.

The site is static files, so accounts are kept by [Supabase](https://supabase.com) (free plan is enough to start). People sign in with an emailed link or with Google. The site stores no passwords.

| Step | Where | What |
|---|---|---|
| 1 | supabase.com | Create a project. Choose the Singapore or Mumbai region |
| 2 | Authentication → URL Configuration | Site URL: the address of the map. Redirect URLs: the same address followed by `**` |
| 3 | Authentication → Providers | Email is on already. For Google, add the client ID and secret from Google Cloud Console; or set `google: false` in `web/config.js` |
| 4 | Project settings → API | Copy the project URL and the **anon / publishable** key into `web/config.js` |
| 5 | This repository | Publish the site again |

Never put the `service_role` key in `web/config.js`: that file is public.

## What sign-in does and does not protect

- It locks the map maker (cutting, drawing, exporting) for ordinary visitors.
- It does not hide the data. Anything a browser can show, a technical person can copy: the map tiles and area files are public files. The same is true of openstreetmap.org.
- If exports ever need to be truly locked, for example when they are sold, the map must be drawn on a server that checks the account first. That also means moving off GitHub Pages, whose rules do not allow running an online business on it.
