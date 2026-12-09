# -*- coding: utf-8 -*-
"""الخادم الآلي — بعد المزامنة: يحفظ الحالة والسجل داخل المنشور (sync/) ليقرأها التشغيل القادم ولوحة المدير."""
import os, json, glob, time, shutil
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..')); SITE = os.path.join(ROOT, 'site'); WORK = os.path.join(ROOT, 'work')
os.makedirs(os.path.join(SITE, 'sync'), exist_ok=True)
if os.path.exists(os.path.join(WORK, 'state.json')): shutil.copy2(os.path.join(WORK, 'state.json'), os.path.join(SITE, 'sync', 'state.json'))
json.dump({'route': sorted(os.path.basename(f) for f in glob.glob(os.path.join(SITE, 'route', 'iraq-*.bqrg.gz')))}, open(os.path.join(SITE, 'sync', 'files.json'), 'w'))
log = open(os.path.join(WORK, 'sync.log'), encoding='utf-8').read().splitlines()[-200:] if os.path.exists(os.path.join(WORK, 'sync.log')) else []
open(os.path.join(SITE, 'sync', 'log.txt'), 'w', encoding='utf-8').write('\n'.join(log))
idx = json.load(open(os.path.join(SITE, 'poi', 'index.json'), encoding='utf-8'))
st = json.load(open(os.path.join(WORK, 'state.json'), encoding='utf-8')) if os.path.exists(os.path.join(WORK, 'state.json')) else {}
json.dump({'at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'places': idx.get('total') or sum(p['n'] for p in idx['parts']),
           'graph': json.load(open(os.path.join(SITE, 'route', 'graph.json'))), 'sources': {k: st.get(k) for k in ('osm', 'overture', 'fsq')},
           'last_ok': st.get('last_ok'), 'last_error': st.get('last_error')}, open(os.path.join(SITE, 'sync', 'status.json'), 'w', encoding='utf-8'), ensure_ascii=False)
print('✔ الحالة محفوظة في site/sync/')
