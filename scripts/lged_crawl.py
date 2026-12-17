import re, sys, json, urllib.request, urllib.parse, concurrent.futures as cf
BASE="https://oldweb.lged.gov.bd"
ROOT="/UploadedDocument/Map/"
pat=re.compile(r'(\d+/\d+/\d+\s+\d+:\d+ [AP]M)\s+(&lt;dir&gt;|\d+)\s+<A HREF="([^"]+)">',re.I)
def ls(path):
    for i in range(4):
        try:
            html=urllib.request.urlopen(BASE+path,timeout=60).read().decode('utf-8','replace'); break
        except Exception as e:
            err=e
    else:
        print("FAIL",path,err,file=sys.stderr); return [],[]
    dirs,files=[],[]
    for d,s,h in pat.findall(html):
        if s.startswith('&lt;'): dirs.append(h)
        else: files.append((h,int(s),d))
    return dirs,files
allfiles=[]; queue=[ROOT]
with cf.ThreadPoolExecutor(8) as ex:
    while queue:
        res=list(ex.map(ls,queue)); queue=[]
        for d,f in res: queue+=d; allfiles+=f
json.dump(allfiles,open(sys.argv[1],'w'))
print(len(allfiles),"files",sum(s for _,s,_ in allfiles)/1e9,"GB")
