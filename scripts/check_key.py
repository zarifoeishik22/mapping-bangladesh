"""config.js is public.  Refuse to publish it with a Supabase key that opens the whole user database.   python check_key.py web/config.js"""
import base64, json, re, sys

text = open(sys.argv[1], encoding='utf-8').read()
bad = re.findall(r'sb_secret_\w+', text)
for body in re.findall(r'eyJ[\w-]+\.([\w-]+)\.[\w-]+', text):                  # older keys are tokens that name their role
    if json.loads(base64.urlsafe_b64decode(body + '=' * (-len(body) % 4))).get('role') != 'anon':
        bad.append(body)
if bad:
    sys.exit('STOP: config.js holds a secret Supabase key.  Use the publishable (anon) key, and replace the secret one in Supabase.')
