// Sign-in through Supabase Auth: Google, or an emailed link.  No passwords, and nothing is kept by this site.
const cfg = window.MAPBD || {};
// lock: false = sign-in is being tried out.  Nothing is locked, and visitors see no trace of it; it shows only in a tab opened with ?signin.
export const lock = cfg.lock !== false;
const trying = (() => { try { if (new URLSearchParams(location.search).has('signin')) sessionStorage.setItem('signin', '1'); return sessionStorage.getItem('signin') === '1'; } catch { return false; } })();
export const on = Boolean(cfg.supabaseUrl && cfg.supabaseKey) && (lock || trying);
let client, user = null;
const listeners = [];
const BASE = new URL('../', import.meta.url).href;

export const who = () => user;
export const allowed = () => !on || !lock || Boolean(user);
export const watch = f => { listeners.push(f); f(user); };

// A reason sign-in cannot work now: the service is asleep or out of reach, or the visitor was sent back with an error.
let trouble = '';
const DOWN = 'Sign-in is not answering right now. The map itself still works. Please try again later.';
const plain = e => /fetch|network|timeout|50\d|540/i.test((e?.message || '') + (e?.status || '')) ? DOWN : 'That did not work: ' + (e?.message || 'unknown error');

export const ready = (async () => {
  if (!on) return;
  const back = new URL(location.href), told = back.searchParams.get('error_description') || new URLSearchParams(back.hash.slice(1)).get('error_description');
  if (told) {
    trouble = /denied|cancel/i.test(told + back.search) ? 'Sign-in was cancelled.' : 'That did not work: ' + told;
    ['error', 'error_code', 'error_description'].forEach(k => back.searchParams.delete(k)); if (/error/.test(back.hash)) back.hash = '';
    history.replaceState(null, '', back);
  }
  try {
    await new Promise((ok, bad) => { const s = document.createElement('script'); s.src = BASE + 'lib/supabase.js'; s.onload = ok; s.onerror = () => bad(Error('network')); document.head.append(s); });
    client = window.supabase.createClient(cfg.supabaseUrl, cfg.supabaseKey, { auth: { flowType: 'pkce' } });
    client.auth.onAuthStateChange((_, s) => { user = s?.user || null; if (user) { trouble = ''; document.getElementById('signin')?.close(); } listeners.forEach(f => f(user)); });
    const { data, error } = await Promise.race([client.auth.getSession(), new Promise(ok => setTimeout(ok, 8000, { error: Error('timeout') }))]); if (error) trouble = plain(error);     // renewing an old session retries for long
    user = data?.session?.user || null;
  } catch (e) { trouble = plain(e); }
  if (told && !user) setTimeout(signIn);                    // sent back without success: say why, also where nothing is locked
})();
// Google's page would show a bare error if the service sleeps or Google is not set up in it, so ask first.
async function hindrance() {
  try {
    const r = await fetch(cfg.supabaseUrl.replace(/\/$/, '') + '/auth/v1/settings', { headers: { apikey: cfg.supabaseKey }, signal: AbortSignal.timeout(8000) });
    return !r.ok ? DOWN : (await r.json()).external?.google === false ? 'Google sign-in is not switched on in Supabase yet.' : '';
  } catch { return DOWN; }
}

const css = `#signin{border:0;border-radius:18px;padding:24px;width:min(360px,calc(100vw - 32px));box-shadow:0 20px 60px rgba(35,39,51,.3);color:#232733;font:15px/1.4 Anek,system-ui,sans-serif}
#signin::backdrop{background:rgba(35,39,51,.38)}#signin h2{margin:0 0 4px;font-size:23px;letter-spacing:0;text-transform:none;color:inherit}#signin p{margin:0 0 16px;color:#5C6070}
#signin input{width:100%;box-sizing:border-box;border:1px solid #D9D5CA;border-radius:10px;padding:9px 12px;font:inherit}
#signin button{font:inherit;font-weight:600;border-radius:10px;padding:9px 12px;width:100%;cursor:pointer;margin-top:9px;border:1px solid #D9D5CA;background:#fff;color:inherit}
#signin .go{background:#64427F;border-color:#64427F;color:#fff}#signin .x{border:0;color:#6F7380;font-weight:500}#signin .or{display:block;text-align:center;margin:11px 0 9px;color:#6F7380}#signin output{display:block;margin-top:11px;color:#64427F}`;

export function signIn(why = lock ? 'Looking at the map is free for everyone. Making and exporting maps needs an account.' : 'Sign-in is being tried out. Making and exporting maps is open to everyone for now.') {
  let d = document.getElementById('signin');
  if (!d) {
    document.head.append(Object.assign(document.createElement('style'), { textContent: css }));
    d = document.createElement('dialog'); d.id = 'signin'; d.setAttribute('aria-labelledby', 'signin-h');
    const google = cfg.google !== false, email = cfg.email === true || !google;
    d.innerHTML = `<form><h2 id="signin-h">Sign in</h2><p></p>${google ? '<button type="button" class="g go">Continue with Google</button>' : ''}${google && email ? '<span class="or">or</span>' : ''}
      ${email ? `<input type="email" required autocomplete="email" placeholder="you@example.com" aria-label="Email address"><button class="${google ? '' : 'go'}">Email me a sign-in link</button>` : ''}
      <button type="button" class="x">Not now</button><output></output></form>`;
    document.body.append(d);
    const say = t => { d.querySelector('output').textContent = t; }, back = () => location.href.replace(/#.*$/, '');
    d.querySelector('form').onsubmit = async ev => { ev.preventDefault(); if (!email) return; if (!client) return say(DOWN); say('Sending…');
      const { error } = await client.auth.signInWithOtp({ email: d.querySelector('input').value.trim(), options: { emailRedirectTo: back() } });
      say(error ? plain(error) : 'Check your inbox and open the link in this browser.'); };
    const g = d.querySelector('.g'); if (g) g.onclick = async () => { say('Opening Google…'); const no = client ? await hindrance() : DOWN; if (no) return say(no);
      const { error } = await client.auth.signInWithOAuth({ provider: 'google', options: { redirectTo: back() } }); if (error) say(plain(error)); };
    d.querySelector('.x').onclick = () => d.close();
  }
  d.querySelector('p').textContent = why; if (trouble || !d.open) d.querySelector('output').textContent = trouble; trouble = '';
  if (!d.open) d.showModal();
}
export const signOut = () => client && client.auth.signOut();
