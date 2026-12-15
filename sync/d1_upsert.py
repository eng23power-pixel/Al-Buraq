# -*- coding: utf-8 -*-
"""تغذية قاعدة بيانات الخادم (Cloudflare D1) بالأماكن — Upsert تدريجي:
 • لكل مكان رقم ثابت = بصمة (الاسم المُطبَّع + الموقع مقرَّباً لـ ~11 م) فيبقى الرقم نفسه بين مزامنة وأخرى.
 • يُرسَل فقط الجديد والمتغيّر، والمختفي يُعلَّم gone=1 (لا يُحذف).
 • ما أُضيف يدوياً (src='manual') لا تلمسه المزامنة أبداً.
 • حدّ الكتابة لكل تشغيل (D1_MAX، بسقف ثابت 8 آلاف — انظر HARD_CAP) يبقيه ضمن الخطة المجانية (100 ألف كتابة يومياً)؛
   الدفعة الأولى (~260 ألف) تكتمل على عدة ليالٍ تلقائياً.
الاستعمال: python d1_upsert.py <مجلد poi> <ids.json.gz السابق> <مجلد إخراج SQL>"""
import os, sys, json, gzip, hashlib, re, time
# 2026-12-16: سقف ثابت 8 آلاف مكان لكل ليلة (≈ 16 ألف كتابة مع فهرس البحث). حد الكتابة المجاني 100 ألف يومياً
# مشترك بين كل تطبيقات حساب Cloudflare (البُراق، عدي، وثيق، الكاروم…)؛ كانت المزامنة تكتب ~80 ألفاً فتستنفده
# الساعة 4 فجراً فيتوقف دخول الموظفين وحفظ الطلبات في التطبيقات الأخرى بقية اليوم. السقف يغلب أي D1_MAX أكبر.
HARD_CAP = 8000
sys.path.insert(0, os.path.dirname(__file__))
from sync import clean
poi, ids_f, out = sys.argv[1], sys.argv[2], sys.argv[3]; MAX = min(int(os.environ.get('D1_MAX', '8000')), HARD_CAP); os.makedirs(out, exist_ok=True)
idx = json.load(open(os.path.join(poi, 'index.json'), encoding='utf-8')); K = idx['kinds']
old = json.loads(gzip.open(ids_f).read()) if os.path.exists(ids_f) else {}
cur = {}; rows = {}
for p in idx['parts']:
    for r in json.load(open(os.path.join(poi, p['f'] + '.json'), encoding='utf-8'))['rows']:
        i = hashlib.sha1(f"{clean(r[0])}|{round(r[1], 4)}|{round(r[2], 4)}".encode()).hexdigest()[:16]
        h = hashlib.sha1(json.dumps([r[0], K[r[3]], r[4] if len(r) > 4 else '', p['name']], ensure_ascii=False).encode()).hexdigest()[:8]
        cur[i] = h; rows[i] = (r, K[r[3]], p['name'])
NQ = lambda r: ' '.join(dict.fromkeys(clean(r[0] + ' ' + (r[4] if len(r) > 4 else '')).replace('|', ' ').split()))[:300]
q = lambda s: "'" + str(s).replace("'", "''") + "'"
todo = [i for i in cur if old.get(i) != cur[i]]; gone = [i for i in old if i not in cur]
now = time.strftime('%Y-%m-%d')
stmts = ["CREATE TABLE IF NOT EXISTS places (id TEXT PRIMARY KEY, name TEXT NOT NULL, alt TEXT, kind TEXT, prov TEXT, lat REAL, lng REAL, src TEXT DEFAULT 'sync', seen TEXT, gone INTEGER DEFAULT 0);",
         # فهرس البحث النصي (FTS5): الاسم والأسماء البديلة مُطبَّعة — rowid = rowid الجدول
         "CREATE VIRTUAL TABLE IF NOT EXISTS places_fts USING fts5(nq, detail=none, tokenize='unicode61');"]
done = dict(old); n = 0
for i in todo[:MAX]:
    r, k, pv = rows[i]
    stmts.append(f"INSERT INTO places (id,name,alt,kind,prov,lat,lng,src,seen,gone) VALUES ({q(i)},{q(r[0])},{q(r[4] if len(r) > 4 else '')},{q(k)},{q(pv)},{r[1]},{r[2]},'sync','{now}',0) "
                 f"ON CONFLICT(id) DO UPDATE SET name=excluded.name,alt=excluded.alt,kind=excluded.kind,prov=excluded.prov,lat=excluded.lat,lng=excluded.lng,seen=excluded.seen,gone=0 WHERE places.src!='manual';")
    stmts.append(f"INSERT OR REPLACE INTO places_fts(rowid,nq) SELECT rowid,{q(NQ(r))} FROM places WHERE id={q(i)} AND src!='manual';")
    done[i] = cur[i]; n += 1
left = MAX - n
for j in range(0, min(len(gone), max(left, 0)), 500):
    ch = gone[j:j + 500]; stmts.append(f"DELETE FROM places_fts WHERE rowid IN (SELECT rowid FROM places WHERE src!='manual' AND id IN ({','.join(q(x) for x in ch)}));"); stmts.append(f"UPDATE places SET gone=1 WHERE src!='manual' AND id IN ({','.join(q(x) for x in ch)});")
    for x in ch: done.pop(x, None)
for c in range(0, len(stmts), 20000):
    open(os.path.join(out, f'part{c // 20000:03d}.sql'), 'w', encoding='utf-8').write('\n'.join(stmts[c:c + 20000]))
gzip.open(os.path.join(out, 'ids2.json.gz.new'), 'wt').write(json.dumps(done, separators=(',', ':')))
print(f'D1: جديد/متغيّر {len(todo)} (يُكتب الآن {n}) · مختفٍ {len(gone)} · ملفات SQL {(len(stmts) + 19999) // 20000}' + (' · البقية في الليلة القادمة' if len(todo) > n else ''))
