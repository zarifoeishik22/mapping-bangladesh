// Sign-in settings.  Leave both empty and the site runs open: anyone can make and export maps.
// Fill them in (Supabase → Project settings → API) and making maps needs an account.  See docs/LOGIN.md.
// The key asked for here is the public "anon / publishable" key.  Never put the service_role key in this file.
window.MAPBD = { supabaseUrl: '', supabaseKey: '', google: true };
