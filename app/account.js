// Sign-in through Supabase Auth: an emailed link, or Google.  No passwords, and nothing is kept by this site.
const cfg = window.MAPBD || {};
export const on = Boolean(cfg.supabaseUrl && cfg.supabaseKey);
let client, user = null;
const listeners = [];
const BASE = new URL('../', import.meta.url).href;

export const who = () => user;
export const allowed = () => !on || Boolean(user);
export const watch = f => { listeners.push(f); f(user); };

export const ready = (async () => {
  if (!on) return;
  await new Promise((ok, bad) => { const s = document.createElement('script'); s.src = BASE + 'lib/supabase.js'; s.onload = ok; s.onerror = bad; document.head.append(s); });
  client = window.supabase.createClient(cfg.supabaseUrl, cfg.supabaseKey, { auth: { flowType: 'pkce' } });
  user = (await client.auth.getSession()).data.session?.user || null;
  client.auth.onAuthStateChange((_, s) => { user = s?.user || null; listeners.forEach(f => f(user)); });
})();

const css = `#signin{border:0;border-radius:18px;padding:24px;width:min(360px,calc(100vw - 32px));box-shadow:0 20px 60px rgba(35,39,51,.3);color:#232733;font:15px/1.4 Anek,system-ui,sans-serif}
#signin::backdrop{background:rgba(35,39,51,.38)}#signin h2{margin:0 0 4px;font-size:23px;letter-spacing:0;text-transform:none;color:inherit}#signin p{margin:0 0 16px;color:#5C6070}
#signin input{width:100%;box-sizing:border-box;border:1px solid #D9D5CA;border-radius:10px;padding:9px 12px;font:inherit}
#signin button{font:inherit;font-weight:600;border-radius:10px;padding:9px 12px;width:100%;cursor:pointer;margin-top:9px;border:1px solid #D9D5CA;background:#fff;color:inherit}
#signin .go{background:#64427F;border-color:#64427F;color:#fff}#signin .x{border:0;color:#6F7380;font-weight:500}#signin output{display:block;margin-top:11px;color:#64427F}`;

export function signIn(why = 'Looking at the map is free for everyone. Making and exporting maps needs an account.') {
  let d = document.getElementById('signin');
  if (!d) {
    document.head.append(Object.assign(document.createElement('style'), { textContent: css }));
    d = document.createElement('dialog'); d.id = 'signin'; d.setAttribute('aria-labelledby', 'signin-h');
    d.innerHTML = `<form><h2 id="signin-h">Sign in</h2><p></p><input type="email" required autocomplete="email" placeholder="you@example.com" aria-label="Email address">
      <button class="go">Email me a sign-in link</button>${cfg.google === false ? '' : '<button type="button" class="g">Continue with Google</button>'}<button type="button" class="x">Not now</button><output></output></form>`;
    document.body.append(d);
    const say = t => { d.querySelector('output').textContent = t; }, back = location.href.replace(/#.*$/, '');
    d.querySelector('form').onsubmit = async ev => { ev.preventDefault(); say('Sending…');
      const { error } = await client.auth.signInWithOtp({ email: d.querySelector('input').value.trim(), options: { emailRedirectTo: back } });
      say(error ? 'That did not work: ' + error.message : 'Check your inbox and open the link on this device.'); };
    const g = d.querySelector('.g'); if (g) g.onclick = async () => { const { error } = await client.auth.signInWithOAuth({ provider: 'google', options: { redirectTo: back } }); if (error) say(error.message); };
    d.querySelector('.x').onclick = () => d.close();
  }
  d.querySelector('p').textContent = why;
  d.showModal();
}
export const signOut = () => client && client.auth.signOut();
