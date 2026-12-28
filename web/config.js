// Sign-in settings.  Leave the first two empty and the site runs open: anyone can make and export maps.
// Fill them in (Supabase → Project settings → API keys) and making maps needs an account.  See docs/LOGIN.md.
// The key asked for here is the public one ("publishable", or "anon" on older projects).  Never put a secret or service_role key in this file.
// email: true only once Supabase sends through your own mail server; its built-in one reaches nobody outside the project's team.
window.MAPBD = { supabaseUrl: '', supabaseKey: '', google: true, email: false };
