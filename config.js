// Sign-in settings.  Leave the first two empty and the site runs open: anyone can make and export maps.
// Fill them in (Supabase → Project settings → API keys) to connect sign-in.  See docs/LOGIN.md.
// The key asked for here is the public one ("publishable", or "anon" on older projects).  Never put a secret or service_role key in this file.
// email: true only once Supabase sends through your own mail server; its built-in one reaches nobody outside the project's team.
// lock: false while sign-in is being tried out: exporting stays open to everyone, and sign-in shows only at …/make/?signin
// lock: true makes maps need an account.  Publish the Google app first (docs/LOGIN.md, 2.3), or only its test users get in.
window.MAPBD = { supabaseUrl: 'https://htjepmejyjhtgdivmhvp.supabase.co', supabaseKey: 'sb_publishable_bgLK63e0bxkLCCd6oG1o4g_s1YIFOu2', google: true, email: false, lock: false };
