import re,sys,urllib.parse,html
from html.parser import HTMLParser
src=sys.argv[1]
s=open(src,encoding='utf-8',errors='ignore').read()
i=s.find('<form id="ParamInfo"'); j=s.find('</form>',i); f=s[i:j]
class P(HTMLParser):
    def __init__(s): super().__init__(); s.out=[]; s.sel=None; s.selv=[]
    def handle_starttag(s,t,a):
        a=dict(a)
        if t=='input':
            ty=(a.get('type') or 'text').lower(); n=a.get('name')
            if not n or 'disabled' in a: return
            if ty in('checkbox','radio'):
                if 'checked' in a: s.out.append((n,a.get('value','on')))
            elif ty in ('button','submit','image','file'): pass
            else: s.out.append((n,a.get('value') or ''))
        elif t=='select': s.sel=a.get('name'); s.selv=[]; s.first=None
        elif t=='option' and s.sel is not None:
            v=a.get('value','')
            if s.first is None: s.first=v
            if 'selected' in a: s.selv.append(v)
        elif t=='textarea' and a.get('name'): s.out.append((a['name'],''))
    def handle_endtag(s,t):
        if t=='select' and s.sel:
            for v in (s.selv or ([s.first] if s.first is not None else [])): s.out.append((s.sel,v))
            s.sel=None
p=P(); p.feed(f)
extra=dict(x.split('=',1) for x in sys.argv[2:])
out=[(k,extra.pop(k,v)) for k,v in p.out]+list(extra.items())
sys.stdout.write(urllib.parse.urlencode(out))
