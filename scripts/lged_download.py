"""Download every PDF listed in the crawl inventory (size-verified, resumable).
usage: lged_download.py <inventory.json> <out_dir>   (inventory from lged_crawl.py)"""
import json,sys,os,re,urllib.request,urllib.parse,concurrent.futures as cf,time
BASE="https://oldweb.lged.gov.bd"; OUT=sys.argv[2]
inv=json.load(open(sys.argv[1]))
# retry failed dir
pat=re.compile(r'(\d+/\d+/\d+\s+\d+:\d+ [AP]M)\s+(&lt;dir&gt;|\d+)\s+<A HREF="([^"]+)">',re.I)
for i in range(5):
    try:
        html=urllib.request.urlopen(BASE+"/UploadedDocument/Map/RAJSHAHI/naogaon/shapahar/",timeout=60).read().decode(); break
    except Exception as e: time.sleep(3)
known={h for h,_,_ in inv}
for d,s,h in pat.findall(html):
    if not s.startswith('&lt;') and h not in known: inv.append((h,int(s),d))
json.dump(inv,open(sys.argv[1],'w'))
pdfs=[(h,s) for h,s,_ in inv if h.lower().endswith('.pdf')]
def get(item):
    h,s=item
    rel=urllib.parse.unquote(h).replace('/UploadedDocument/Map/','')
    dst=os.path.join(OUT,rel)
    if os.path.exists(dst) and os.path.getsize(dst)==s: return None
    os.makedirs(os.path.dirname(dst),exist_ok=True)
    for i in range(5):
        try:
            data=urllib.request.urlopen(BASE+urllib.parse.quote(urllib.parse.unquote(h)),timeout=120).read()
            if len(data)==s:
                open(dst,'wb').write(data); return None
            err=f"size {len(data)}!={s}"
        except Exception as e: err=str(e)
        time.sleep(2*(i+1))
    return (h,err)
with cf.ThreadPoolExecutor(6) as ex: fails=[r for r in ex.map(get,pdfs) if r]
print(len(pdfs),"pdfs;",len(fails),"failed"); [print(f) for f in fails]
