# -*- coding: utf-8 -*-
"""الخادم الآلي — قبل المزامنة: يُنزّل ما هو منشور الآن (خادم البيانات، وإن لم يوجد بعد: موقع البُراق)
إلى site/ حتى يقارن به ويبني فوقه. Cloudflare Pages ينشر المجلد كاملاً، فلا بد أن يحوي كل ما يُخدَم."""
import os, sys, json, urllib.request
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..')); SITE = os.path.join(ROOT, 'site'); WORK = os.path.join(ROOT, 'work')
DATA = os.environ.get('BQ_DATA_URL', 'https://engiq-buraq-data.pages.dev/'); APP = 'https://buraq.engiq.org/'
def get(u, t=300):
    with urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'Buraq-Sync/1.0'}), timeout=t) as r: return r.read()
def save(rel, b):
    p = os.path.join(SITE, *rel.split('/')); os.makedirs(os.path.dirname(p), exist_ok=True); open(p, 'wb').write(b)
os.makedirs(SITE, exist_ok=True); os.makedirs(WORK, exist_ok=True)
src = None
for base, poi, route in ((DATA, 'poi/', 'route/'), (APP, 'gis/poi/', 'route/')):
    try:
        idx = json.loads(get(base + poi + 'index.json', 60)); g = json.loads(get(base + route + 'graph.json', 60)); src = (base, poi, route); break
    except Exception as e: print('  ', base, 'غير متاح:', e)
if not src: sys.exit('لا مصدر للبيانات المنشورة')
base, poi, route = src; print('المنشور حالياً من:', base)
if base != DATA and os.path.exists(os.path.join(WORK, 'state.json')):
    os.remove(os.path.join(WORK, 'state.json')); print('  خادم البيانات غير منشور بعد ⇒ إعادة بناء كاملة')
save('poi/index.json', json.dumps(idx, ensure_ascii=False, separators=(',', ':')).encode())
for p in idx['parts']: save(f"poi/{p['f']}.json", get(base + poi + p['f'] + '.json'))
save('route/graph.json', json.dumps(g).encode())
files = {os.path.basename(g['file'])}
if base == DATA:
    try: files |= set(json.loads(get(DATA + 'sync/files.json', 30)).get('route', []))
    except Exception: pass
for f in files:
    try: save('route/' + f, get(base + route + f, 900)); print('  ✔ route/' + f)
    except Exception as e: print('  ⚠', f, e)
for f in ('state.json', 'ids2.json.gz'):   # حالة المزامنة وخريطة D1 السابقة (تُحفظ مع المنشور)
    try:
        b = get(DATA + 'sync/' + f, 60); save('sync/' + f, b)
        if f == 'state.json' and not os.path.exists(os.path.join(WORK, 'state.json')): open(os.path.join(WORK, 'state.json'), 'wb').write(b)
    except Exception: pass
open(os.path.join(SITE, '_headers'), 'w').write('/*\n  Access-Control-Allow-Origin: *\n  Cache-Control: public, max-age=300\n/route/*.gz\n  Cache-Control: public, max-age=31536000, immutable\n')
print('جاهز:', sum(p['n'] for p in idx['parts']), 'مكان')
