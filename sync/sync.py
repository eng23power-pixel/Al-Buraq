# -*- coding: utf-8 -*-
"""
🔄 مزامنة البُراق التلقائية — Auto-Sync Pipeline
================================================
يجلب آخر بيانات العراق من المصادر المفتوحة، ويبني منها شبكة الطرق وقاعدة الأماكن،
ويدمجها بلا تكرار، ويفحصها، ثم ينشرها — كل ذلك فقط حين يتغيّر المصدر فعلاً.

  المصدر                     يُحدِّث                         الترخيص
  OpenStreetMap (Geofabrik)  شبكة الطرق + الأماكن + الشوارع   ODbL 1.0
  Overture Maps (places)     الأماكن (GeoParquet)            CDLA-Permissive-2.0
  Foursquare OS Places       الأماكن (GeoParquet)            Apache-2.0

المراحل:  check → fetch → build → merge → validate → publish → deploy
  python sync.py              تشغيل عادي (يتخطّى ما لم يتغيّر)
  python sync.py --check      فحص الإصدارات فقط، بلا تنزيل
  python sync.py --force      إعادة البناء حتى لو لم يتغيّر شيء
  python sync.py --no-deploy  يبني وينسخ للمصدر لكن لا ينشر للموقع
  python sync.py --only poi   الأماكن فقط (أو: route)

مبدأ «لا تكرار»: كل مزامنة تعيد بناء القاعدة كاملةً من طبقات ثابتة الترتيب
(الأساس المنسَّق ← OSM ← Overture ← Foursquare ← تعديلات المدير)، فلا يتراكم
شيء من تشغيل لآخر. وبين المصادر: الاسم المُطبَّع + المسافة + النوع يكشفان المكرّر،
ويبقى السجل الأعلى أولوية وتُضاف أسماء المكرّرات إليه كأسماء بديلة.
"""
import os, sys, json, re, time, math, hashlib, shutil, subprocess, urllib.request, urllib.parse, collections, datetime, traceback, glob

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from kinds import ov_kind, fsq_kind

CFG = json.load(open(os.environ.get('BQ_SYNC_CONFIG') or os.path.join(HERE, 'config.json'), encoding='utf-8'))
def P(*a): return os.path.normpath(os.path.join(HERE, *a))
SERVER  = P(CFG['server_dir']); SOURCE = P(CFG['source_dir'])
WORK    = P(CFG['work_dir']);   STATE_F = os.path.join(WORK, 'state.json')
LOG_F   = os.path.join(WORK, 'sync.log')
BBOX    = CFG['bbox']           # [lat_min, lng_min, lat_max, lng_max]
POI_LIVE = os.path.join(SOURCE, *CFG.get('poi_subdir', 'gis/poi').split('/'))   # الحاسبة: source/gis/poi · الخادم الآلي: site/poi
ENGINE  = P(CFG['engine']) if CFG.get('engine') else os.path.join(SOURCE, 'route', 'bqroute.js')
os.makedirs(WORK, exist_ok=True)

def log(*a):
    s = time.strftime('%Y-%m-%d %H:%M:%S ') + ' '.join(str(x) for x in a)
    print(s, flush=True)
    with open(LOG_F, 'a', encoding='utf-8') as f: f.write(s + '\n')

def http(url, timeout=60, head=False, token=None):
    rq = urllib.request.Request(url, method='HEAD' if head else 'GET', headers={'User-Agent': 'Buraq-Sync/1.0 (+https://buraq.engiq.org)'})
    if token: rq.add_header('Authorization', 'Bearer ' + token)
    return urllib.request.urlopen(rq, timeout=timeout)

def load_state():
    try: return json.load(open(STATE_F, encoding='utf-8'))
    except Exception: return {}
def save_state(s):
    tmp = STATE_F + '.tmp'; json.dump(s, open(tmp, 'w', encoding='utf-8'), ensure_ascii=False, indent=1); os.replace(tmp, STATE_F)

# ─────────────────────────── 1) فحص الإصدارات (خفيف جداً: بضعة كيلوبايت) ───────────────────────────
def ver_osm():
    """Geofabrik يحدّث ملف العراق يومياً. بصمة md5 تكفي لمعرفة التغيّر بلا تنزيل 90 ميغابايت."""
    md5 = http(CFG['osm']['url'] + '.md5', 30).read().decode().split()[0]
    ts = ''
    try:
        st = http(CFG['osm']['state_url'], 30).read().decode()
        m = re.search(r'timestamp=(\S+)', st); ts = m.group(1).replace('\\', '') if m else ''
    except Exception: pass
    return {'id': md5, 'date': ts[:10]}

def ver_overture():
    """أحدث إصدار من كتالوج STAC الرسمي (شهري تقريباً)، والبديل: قائمة مجلدات S3."""
    try:
        cat = json.load(http('https://stac.overturemaps.org/catalog.json', 30))
        rels = sorted(l['href'].split('/')[-2] if l['href'].endswith('catalog.json') else l['href'].strip('./').split('/')[0]
                      for l in cat.get('links', []) if l.get('rel') == 'child')
        rels = [r for r in rels if re.match(r'^\d{4}-\d{2}-\d{2}\.\d+$', r)]
        if rels: return {'id': rels[-1], 'date': rels[-1][:10]}
    except Exception as e: log('  STAC تعذّر، أجرّب S3:', e)
    x = http('https://overturemaps-us-west-2.s3.amazonaws.com/?list-type=2&prefix=release/&delimiter=/', 30).read().decode()
    rels = sorted(re.findall(r'<Prefix>release/(\d{4}-\d{2}-\d{2}\.\d+)/</Prefix>', x))
    return {'id': rels[-1], 'date': rels[-1][:10]}

def ver_fsq():
    """قائمة إصدارات Foursquare على Hugging Face (مفتوحة للقراءة؛ التنزيل يحتاج HF_TOKEN)."""
    x = json.load(http('https://huggingface.co/api/datasets/foursquare/fsq-os-places/tree/main/release', 30))
    dts = sorted(d['path'].split('dt=')[1] for d in x if 'dt=' in d.get('path', ''))
    return {'id': dts[-1], 'date': dts[-1]}

SOURCES = {'osm': ver_osm, 'overture': ver_overture, 'fsq': ver_fsq}

def check(state, force=False):
    changed = {}
    for k, fn in SOURCES.items():
        if not CFG[k].get('enabled', True): continue
        try:
            v = fn(); old = state.get(k, {}).get('id')
            changed[k] = force or v['id'] != old
            log(f'  {k:9s} upstream={v["id"]}  local={old}  {"⬅ جديد" if v["id"] != old else "بلا تغيير"}')
            state.setdefault('upstream', {})[k] = v
        except Exception as e:
            log(f'  {k:9s} ⚠ تعذّر الفحص: {e}'); changed[k] = False
    return changed

# ─────────────────────────── 2) التنزيل ───────────────────────────
def fetch_osm(state):
    dst = P(CFG['osm']['pbf']); tmp = dst + '.part'
    log('  تنزيل', CFG['osm']['url'])
    with http(CFG['osm']['url'], 600) as r, open(tmp, 'wb') as f: shutil.copyfileobj(r, f, 1 << 20)
    h = hashlib.md5(open(tmp, 'rb').read()).hexdigest()
    if h != state['upstream']['osm']['id']: os.remove(tmp); raise RuntimeError('بصمة md5 لا تطابق — ملف تالف، أُلغي')
    if os.path.exists(dst): shutil.copy2(dst, dst + '.prev')
    os.replace(tmp, dst); log('  ✔ iraq.osm.pbf', round(os.path.getsize(dst) / 1e6, 1), 'MB')

def duck():
    import duckdb
    c = duckdb.connect()
    c.sql("INSTALL httpfs; LOAD httpfs; INSTALL spatial; LOAD spatial;")
    # Overture مفتوح للعموم: مفتاح فارغ = وصول مجهول (يتجاهل أي مفاتيح AWS في الجهاز)
    c.sql("CREATE OR REPLACE SECRET ovt (TYPE s3, KEY_ID '', SECRET '', REGION 'us-west-2', SCOPE 's3://overturemaps-us-west-2');")
    tok = os.environ.get('HF_TOKEN') or CFG['fsq'].get('hf_token', '')
    if tok: c.sql(f"CREATE OR REPLACE SECRET hf (TYPE huggingface, TOKEN '{tok}');")
    return c

def fetch_overture(state):
    rel = state['upstream']['overture']['id']; out = os.path.join(WORK, 'overture_places.parquet')
    la0, lo0, la1, lo1 = BBOX
    log('  Overture', rel, '— قراءة جزء العراق فقط من GeoParquet (فلترة bbox على الخادم)')
    c = duck()
    c.sql(f"""COPY (
      SELECT id, names.primary AS n, names.common['ar'] AS ar, names.common['en'] AS en,
             basic_category AS cat, taxonomy.primary AS tx, confidence AS conf, operating_status AS st,
             addresses[1].country AS cc, ST_Y(geometry) AS lat, ST_X(geometry) AS lng
      FROM read_parquet('s3://overturemaps-us-west-2/release/{rel}/theme=places/type=place/*')
      WHERE bbox.xmin BETWEEN {lo0} AND {lo1} AND bbox.ymin BETWEEN {la0} AND {la1}
    ) TO '{out.replace(os.sep, '/')}' (FORMAT parquet)""")
    n = c.sql(f"select count(*) from '{out.replace(os.sep, '/')}'").fetchall()[0][0]
    log('  ✔ Overture', n, 'سجل'); return out

def fetch_fsq(state):
    dt = state['upstream']['fsq']['id']; out = os.path.join(WORK, 'fsq_places.parquet')
    if not (os.environ.get('HF_TOKEN') or CFG['fsq'].get('hf_token')):
        raise RuntimeError('Foursquare يحتاج HF_TOKEN (حساب Hugging Face مجاني + قبول شروط المجموعة) — تخطّيته')
    log('  Foursquare', dt, '— فلترة العراق من ملفات parquet العالمية (قد يأخذ دقائق)')
    c = duck()
    c.sql(f"""COPY (
      SELECT fsq_place_id AS id, name AS n, latitude AS lat, longitude AS lng, fsq_category_labels AS labels,
             date_refreshed AS ref, date_closed AS closed
      FROM read_parquet('hf://datasets/foursquare/fsq-os-places/release/dt={dt}/places/parquet/*.parquet')
      WHERE country = 'IQ' AND date_closed IS NULL
    ) TO '{out.replace(os.sep, '/')}' (FORMAT parquet)""")
    n = c.sql(f"select count(*) from '{out.replace(os.sep, '/')}'").fetchall()[0][0]
    log('  ✔ Foursquare', n, 'سجل'); return out

# ─────────────────────────── 3) البناء ───────────────────────────
def run(cmd, cwd=None):
    log('  $', ' '.join(cmd))
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    for l in (r.stdout + r.stderr).strip().splitlines()[-8:]: log('    ', l)
    if r.returncode: raise RuntimeError(f'فشل: {cmd[1] if len(cmd) > 1 else cmd[0]} (رمز {r.returncode})')

def build_osm_layers():
    pbf = P(CFG['osm']['pbf'])
    run([sys.executable, os.path.join(HERE, 'osmpoi.py'),  pbf, os.path.join(WORK, 'osm_ar.json')])
    run([sys.executable, os.path.join(HERE, 'streets.py'), pbf, os.path.join(WORK, 'osm_streets.json')])

def build_route(state):
    pbf = P(CFG['osm']['pbf']); rd = os.path.join(SERVER, 'routing'); tag = (state['upstream']['osm'].get('date') or time.strftime('%Y-%m-%d')).replace('-', '')
    raw = os.path.join(WORK, f'iraq-{tag}.bqrg')
    run([sys.executable, os.path.join(rd, 'extract.py'), pbf, raw], cwd=rd)
    run([sys.executable, os.path.join(rd, 'pack.py'), raw + '.pkl', raw], cwd=rd)
    import gzip
    with open(raw, 'rb') as f, gzip.open(raw + '.gz', 'wb', 9) as g: shutil.copyfileobj(f, g, 1 << 20)
    for x in (raw + '.pkl',):
        try: os.remove(x)
        except Exception: pass
    return raw, tag

# ─────────────────────────── 4) الدمج بلا تكرار ───────────────────────────
_TR = [('إ','ا'),('أ','ا'),('آ','ا'),('ٱ','ا'),('ة','ه'),('ى','ي'),('ؤ','و'),('ئ','ي'),('ء',''),('گ','ك'),('ک','ك'),('ی','ي'),('چ','ج'),('پ','ب'),('ژ','ز'),('ڤ','ف')]
def clean(s):  # مطابقة لـ Geo.clean في التطبيق
    s = re.sub(r'[ً-ْـٰ]', '', str(s or ''))
    for a, b in _TR: s = s.replace(a, b)
    return re.sub(r'\s+', ' ', s).strip().lower()
# كلمات النوع لا تميّز مكاناً عن آخر: «مطعم الريم» = «الريم»
STOP = set(clean(w) for w in 'مطعم مطاعم مقهى كافيه كوفي صيدلية صيدليه مستشفى مستشفي عيادة عياده مجمع مركز شركة شركه مكتب محل محلات معرض اسواق سوبرماركت فندق جامع مسجد مدرسة مدرسه روضة جامعة كلية معهد مخبز افران صالون قاعة قاعه شارع فرع ال the restaurant cafe coffee pharmacy hospital clinic center centre company office store shop market hotel mosque school branch co ltd'.split())
AR_RE = re.compile(r'[؀-ۿ]')
def toks(s): return [t for t in re.split(r'[^\w]+', clean(s)) if t and t not in STOP and len(t) > 1]
def same_name(a, b, near=True):
    """a,b: قوائم كلمات مُطبَّعة. near=صحيح إذا كانا ضمن 150 م (يسمح بالاحتواء)."""
    if not a or not b: return False
    A, B = set(a), set(b)
    if A == B: return True
    if len(A) >= 2 and len(B) >= 2 and len(A & B) / len(A | B) >= 0.6: return True
    if near:
        s1, s2 = sorted((' '.join(a), ' '.join(b)), key=len)
        if len(s1.split()) >= 2 and len(s1) >= 6 and s1 in s2: return True
    return False
BIG = {'شارع','طريق','طريق رئيسي','طريق سريع','جسر','نفق','حي','منطقة','قرية','مدينة','ناحية','قضاء','جبل','نهر','بحيرة'}
def dist_m(la1, lo1, la2, lo2): return math.hypot((la1 - la2) * 111320, (lo1 - lo2) * 111320 * math.cos(math.radians(la1)))

class Merger:
    """شبكة مكانية 0.01° (~1 كم). كل سجل جديد يُقارن بما حوله فقط ⇒ سريع حتى مع نصف مليون مكان."""
    def __init__(s, index):
        s.idx = index; s.parts = index['parts']; s.K = list(index['kinds']); s.KI = {k: i for i, k in enumerate(s.K)}
        s.rows = {p['i']: [] for p in s.parts}; s.grid = collections.defaultdict(list); s.stat = collections.Counter(); s.dup = collections.Counter(); s.sample = [] if os.environ.get('BQ_SAMPLE') else None
    def kid(s, k):
        if k not in s.KI: s.KI[k] = len(s.K); s.K.append(k)
        return s.KI[k]
    def prov(s, la, lo):
        inb = [p for p in s.parts if p['b'][0] <= la <= p['b'][2] and p['b'][1] <= lo <= p['b'][3]]
        if inb: return min(inb, key=lambda p: (p['b'][2] - p['b'][0]) * (p['b'][3] - p['b'][1]))['i']
        return min(s.parts, key=lambda p: (la - (p['b'][0] + p['b'][2]) / 2) ** 2 + (lo - (p['b'][1] + p['b'][3]) / 2) ** 2)['i']
    def find(s, tk, la, lo, kind, alts, strict=False):
        R = 1500 if kind in BIG else 150; rng = 2 if kind in BIG else 1
        gy, gx = round(la * 100), round(lo * 100)
        for dy in range(-rng, rng + 1):
            for dx in range(-rng, rng + 1):
                for e in s.grid.get((gy + dy, gx + dx), ()):
                    d = dist_m(la, lo, e['la'], e['lo'])
                    if d > (1500 if (e['k'] in BIG and kind in BIG) else 150): continue   # الشوارع/المناطق تُقارن بمثلها فقط على 1.5 كم
                    nr = d <= 150
                    if strict:   # داخل الأساس: الاسم نفسه حرفياً (بعد التطبيع) والنوع نفسه فقط
                        if set(tk) == set(e['tk']) and kind == e['k']: return e
                        continue
                    if same_name(tk, e['tk'], nr) or any(same_name(t, e['tk'], nr) for t in alts) or any(same_name(tk, t, nr) for t in e['at']): return e
        return None
    def add(s, src, nm, la, lo, kind, alt='', trust=False):
        if not nm or not (BBOX[0] <= la <= BBOX[2] and BBOX[1] <= lo <= BBOX[3]): return
        nm = re.sub(r'\s+', ' ', str(nm)).strip()[:120]
        alt_list = [a.strip() for a in str(alt or '').split('|') if a.strip() and a.strip() != nm]
        tk = toks(nm); atk = [toks(a) for a in alt_list]; atk = [t for t in atk if t]
        if not tk and not atk: return
        e = s.find(tk, la, lo, kind, atk, strict=trust)
        if e and s.sample is not None and len(s.sample) < 4000: s.sample.append((src, nm, e['row'][0], round(dist_m(la, lo, e['la'], e['lo']))))
        if e:  # مكرّر: نحتفظ بالأعلى أولوية ونضيف الاسم الجديد كاسم بديل (يحسّن البحث)
            s.dup[src] += 1
            r = e['row']; have = set(clean(x) for x in [r[0]] + (r[4].split(' | ') if r[4] else []))
            for x in [nm] + alt_list:
                if clean(x) not in have and len(r[4]) < 160: r[4] = (r[4] + ' | ' if r[4] else '') + x; have.add(clean(x)); e['at'].append(toks(x))
            return
        pi = s.prov(la, lo); row = [nm, round(la, 5), round(lo, 5), s.kid(kind), ' | '.join(dict.fromkeys(alt_list))[:160]]
        s.rows[pi].append(row); s.stat[src] += 1
        s.grid[(round(la * 100), round(lo * 100))].append({'tk': tk, 'at': atk, 'la': la, 'lo': lo, 'k': kind, 'row': row})

def merge(have):
    import duckdb
    base_dir = P(CFG['poi']['base_dir'])           # الأساس المنسَّق (قبل 17.230.1) — يُقرأ ولا يُعدَّل أبداً
    idx = json.load(open(os.path.join(base_dir, 'index.json'), encoding='utf-8'))
    M = Merger(idx); K0 = idx['kinds']
    # ① الأساس: بيانات التطبيق الأصلية (GeoNames، OCHA، تصحيحات يدوية سابقة)
    for p in idx['parts']:
        for r in json.load(open(os.path.join(base_dir, p['f'] + '.json'), encoding='utf-8'))['rows']:
            M.add('base', r[0], r[1], r[2], K0[r[3]], r[4] if len(r) > 4 else '', trust=True)   # الأساس كما هو — لا يُدمج بعضه ببعض
    # ② OSM: الأماكن العربية ثم الشوارع
    sys.path.insert(0, HERE); from osm_kinds import kname
    for f, street in (('osm_ar.json', False), ('osm_streets.json', True)):
        fp = os.path.join(WORK, f)
        if not os.path.exists(fp): log('  ⚠ لا يوجد', f, '— شغّل مرحلة OSM'); continue
        for nm, la, lo, kind, alt in json.load(open(fp, encoding='utf-8')):
            M.add('osm', nm, la, lo, kind if street else kname(kind, nm), alt)
    # ③ Overture: ثقة كافية، غير مغلق، داخل العراق
    fp = os.path.join(WORK, 'overture_places.parquet')
    if os.path.exists(fp):
        mc = CFG['overture']['min_conf']
        for i, n, ar, en, cat, tx, conf, st, cc, la, lo in duckdb.sql(f"select id,n,ar,en,cat,tx,conf,st,cc,lat,lng from '{fp.replace(os.sep, '/')}'").fetchall():
            if st and st != 'open': continue
            if cc and cc != 'IQ': continue
            if (conf or 0) < (mc if (AR_RE.search(n or '') or ar) else mc + 0.15): continue
            nm = ar or n; alt = ' | '.join(x for x in (n, en) if x and x != nm)
            M.add('overture', nm, la, lo, ov_kind(cat, tx), alt)
    # ④ Foursquare
    fp = os.path.join(WORK, 'fsq_places.parquet')
    if os.path.exists(fp):
        cut = (datetime.date.today() - datetime.timedelta(days=365 * CFG['fsq']['max_age_years'])).isoformat()
        for i, n, la, lo, labels, ref in duckdb.sql(f"select id,n,lat,lng,labels,cast(ref as varchar) from '{fp.replace(os.sep, '/')}'").fetchall():
            if ref and ref < cut: continue
            M.add('fsq', n, la, lo, fsq_kind(labels))
    # ⑤ تعديلات المدير — تبقى بعد كل مزامنة
    ov = os.path.join(HERE, 'overrides.json')
    if os.path.exists(ov):
        o = json.load(open(ov, encoding='utf-8'))
        hide = [(clean(h[0]), h[1], h[2]) for h in o.get('hide', [])]
        if hide:
            for pi in M.rows:
                M.rows[pi] = [r for r in M.rows[pi] if not any(clean(r[0]) == h[0] and dist_m(r[1], r[2], h[1], h[2]) < 100 for h in hide)]
        for nm, la, lo, kind, *alt in o.get('add', []): M.add('admin', nm, la, lo, kind, alt[0] if alt else '')
    if M.sample is not None: json.dump(M.sample, open(os.path.join(WORK, 'dup_sample.json'), 'w', encoding='utf-8'), ensure_ascii=False)
    log('  جديد حسب المصدر:', dict(M.stat), '· مكرّرات دُمجت:', dict(M.dup))
    return M

def write_poi(M, out_dir):
    os.makedirs(out_dir, exist_ok=True); idx = json.loads(json.dumps(M.idx)); idx['kinds'] = M.K
    tot = 0
    for p in idx['parts']:
        rows = sorted(M.rows[p['i']], key=lambda r: (r[1], r[2]))   # ترتيب ثابت ⇒ البصمة لا تتغيّر إن لم تتغيّر البيانات
        s = json.dumps({'n': len(rows), 'rows': rows}, ensure_ascii=False, separators=(',', ':'))
        open(os.path.join(out_dir, p['f'] + '.json'), 'w', encoding='utf-8').write(s)
        p['n'] = len(rows); p['sz'] = len(s.encode()); p['h'] = hashlib.sha1(s.encode()).hexdigest()[:10]; tot += len(rows)
    idx['v'] = int(time.strftime('%Y%m%d')); idx['total'] = tot; idx['synced'] = time.strftime('%Y-%m-%dT%H:%M:%S')
    idx['src'] = 'Base · OpenStreetMap (ODbL) · Overture Maps (CDLA-Permissive-2.0) · Foursquare OS Places (Apache-2.0) · GeoNames (CC BY 4.0)'
    open(os.path.join(out_dir, 'index.json'), 'w', encoding='utf-8').write(json.dumps(idx, ensure_ascii=False, separators=(',', ':')))
    return idx

# ─────────────────────────── 5) بوابات الفحص ───────────────────────────
def validate_poi(new_idx, live_dir):
    errs = []; old = None
    try: old = json.load(open(os.path.join(live_dir, 'index.json'), encoding='utf-8'))
    except Exception: pass
    for p in new_idx['parts']:
        if p['sz'] > 24e6: errs.append(f"{p['name']}: {p['sz']/1e6:.1f} MB أكبر من حد Cloudflare")
    if old:
        on = sum(p['n'] for p in old['parts']); nn = new_idx['total']
        if nn < on * (1 - CFG['poi']['max_drop']): errs.append(f'العدد هبط من {on} إلى {nn} (> {int(CFG["poi"]["max_drop"]*100)}%)')
        om = {p['i']: p['n'] for p in old['parts']}
        for p in new_idx['parts']:
            if om.get(p['i'], 0) > 500 and p['n'] < om[p['i']] * 0.8: errs.append(f"{p['name']}: هبط من {om[p['i']]} إلى {p['n']}")
    return errs

def validate_route(new_raw):
    if os.path.getsize(new_raw + '.gz') > 24.5e6: return [f'ملف الشبكة {os.path.getsize(new_raw + ".gz")/1e6:.1f} MB يتجاوز حد Cloudflare (25)']
    """يحسب 40 مساراً ثابتاً بالمحرك نفسه الذي في الهاتف على الشبكة الجديدة والقديمة ويقارن."""
    live = json.load(open(os.path.join(SOURCE, 'route', 'graph.json'), encoding='utf-8'))
    old_gz = os.path.join(SOURCE, live['file'].replace('/', os.sep))
    r = subprocess.run(['node', os.path.join(HERE, 'route_check.mjs'), ENGINE, new_raw, old_gz],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    log('    ' + (r.stdout.strip().splitlines() or ['؟'])[-1])
    if r.returncode: return [(r.stdout + r.stderr).strip().splitlines()[-1] if (r.stdout + r.stderr).strip() else 'route_check فشل']
    return []

# ─────────────────────────── 6) النشر ───────────────────────────
def backup(src_dir, name, keep=3):
    root = os.path.join(SERVER, 'backups', 'auto_sync', name); os.makedirs(root, exist_ok=True)
    dst = os.path.join(root, time.strftime('%Y%m%d-%H%M'))
    if os.path.isdir(src_dir): shutil.copytree(src_dir, dst)
    for old in sorted(os.listdir(root))[:-keep]: shutil.rmtree(os.path.join(root, old), ignore_errors=True)

def publish_poi(tmp_dir):
    live = POI_LIVE; backup(live, 'poi')
    for f in os.listdir(tmp_dir): shutil.copy2(os.path.join(tmp_dir, f), os.path.join(live, f))
    log('  ✔ نُسخت الأماكن إلى', live)

def publish_route(raw, tag, osm_date):
    rdir = os.path.join(SOURCE, 'route'); live = json.load(open(os.path.join(rdir, 'graph.json'), encoding='utf-8'))
    name = f'iraq-{tag}.bqrg.gz'; shutil.copy2(raw + '.gz', os.path.join(rdir, name))
    g = {'v': tag, 'file': 'route/' + name, 'size': os.path.getsize(raw + '.gz'), 'osm': osm_date}
    tmp = os.path.join(rdir, 'graph.json.tmp'); json.dump(g, open(tmp, 'w', encoding='utf-8')); os.replace(tmp, os.path.join(rdir, 'graph.json'))
    keep = {name, os.path.basename(live['file'])}   # نُبقي السابقة لاحتياط الأجهزة التي لم تحدّث الفهرس بعد
    for f in glob.glob(os.path.join(rdir, 'iraq-*.bqrg.gz')):
        if os.path.basename(f) not in keep: os.remove(f)
    log('  ✔ شبكة الطرق', name, round(g['size'] / 1e6, 1), 'MB')

def deploy():
    cmd = CFG.get('deploy_cmd')
    if not cmd: log('  (لا أمر نشر في config.json — النشر يدوي)'); return
    log('  نشر للموقع:', cmd)
    r = subprocess.run(cmd, cwd=SERVER, shell=True, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding='utf-8', errors='replace')
    for l in (r.stdout + r.stderr).strip().splitlines()[-6:]: log('    ', l)
    if r.returncode: raise RuntimeError('فشل النشر')

def notify(text):
    """Webhook اختياري (تيليجرام أو أي رابط) — لإعلامك بنتيجة كل مزامنة."""
    w = dict(CFG.get('notify') or {})
    for k, e in (('telegram_token', 'TELEGRAM_TOKEN'), ('telegram_chat', 'TELEGRAM_CHAT'), ('webhook_url', 'NOTIFY_WEBHOOK')):
        if os.environ.get(e): w[k] = os.environ[e]
    try:
        if w.get('telegram_token') and w.get('telegram_chat'):
            d = urllib.parse.urlencode({'chat_id': w['telegram_chat'], 'text': text}).encode()
            urllib.request.urlopen(f"https://api.telegram.org/bot{w['telegram_token']}/sendMessage", d, timeout=20)
        if w.get('webhook_url'):
            rq = urllib.request.Request(w['webhook_url'], json.dumps({'app': 'buraq-sync', 'text': text}).encode(), {'Content-Type': 'application/json'})
            urllib.request.urlopen(rq, timeout=20)
    except Exception as e: log('  تنبيه لم يُرسل:', e)

# ─────────────────────────── التشغيل ───────────────────────────
def main():
    a = sys.argv[1:]; force = '--force' in a; only = a[a.index('--only') + 1] if '--only' in a else None
    lock = os.path.join(WORK, 'sync.lock')
    if os.path.exists(lock) and time.time() - os.path.getmtime(lock) < 6 * 3600: log('مزامنة أخرى تعمل — خروج'); return 0
    open(lock, 'w').write(str(os.getpid()))
    st = load_state(); report = []
    try: os.remove(os.path.join(WORK, 'changed'))
    except Exception: pass
    try:
        log('═══ مزامنة البُراق ═══')
        ch = check(st, force)
        if '--check' in a: save_state(st); return 0
        if not (os.environ.get('HF_TOKEN') or CFG['fsq'].get('hf_token')): ch['fsq'] = False   # بلا مفتاح لا فائدة من إعادة البناء لأجله
        do_route = ch.get('osm') and only in (None, 'route') and CFG['route'].get('enabled', True)
        do_poi = any(ch.get(k) for k in ('osm', 'overture', 'fsq')) and only in (None, 'poi')
        got = set()   # المصادر التي جُلبت فعلاً — وحدها تُسجَّل «مُزامَنة»
        if ch.get('osm') and (do_route or do_poi): fetch_osm(st); got.add('osm')
        if do_poi:
            if ch.get('osm') or not os.path.exists(os.path.join(WORK, 'osm_ar.json')): build_osm_layers()
            if ch.get('overture') or not os.path.exists(os.path.join(WORK, 'overture_places.parquet')):
                try: fetch_overture(st); got.add('overture')
                except Exception as e: log('  ⚠ Overture:', e)
            if CFG['fsq'].get('enabled') and (ch.get('fsq') or not os.path.exists(os.path.join(WORK, 'fsq_places.parquet'))):
                try: fetch_fsq(st); got.add('fsq')
                except Exception as e: log('  ⚠ Foursquare:', e)
            M = merge(st); tmp = os.path.join(WORK, 'poi_out'); shutil.rmtree(tmp, ignore_errors=True)
            idx = write_poi(M, tmp); errs = validate_poi(idx, POI_LIVE)
            if errs and '--accept' not in a: raise RuntimeError('فحص الأماكن رفض النشر (راجع ثم شغّل --accept إن كان الهبوط مقصوداً): ' + ' · '.join(errs))
            try: live_h = [p.get('h') for p in json.load(open(os.path.join(SOURCE, 'gis', 'poi', 'index.json'), encoding='utf-8'))['parts']]
            except Exception: live_h = None
            if live_h == [p['h'] for p in idx['parts']] and not force: log('  الأماكن مطابقة للمنشور — لا نشر')
            else: publish_poi(tmp); report.append(f"الأماكن: {idx['total']:,}")
        if do_route:
            raw, tag = build_route(st); errs = validate_route(raw)
            if errs: raise RuntimeError('فحص شبكة الطرق رفض النشر: ' + ' · '.join(errs))
            publish_route(raw, tag, st['upstream']['osm'].get('date', '')); report.append('شبكة الطرق: ' + tag)
            for x in (raw, raw + '.gz', raw + '.wid'):
                try: os.remove(x)
                except Exception: pass
        if report:
            if '--no-deploy' not in a: deploy()
            for k in ('osm', 'overture', 'fsq'):
                if k in got: st[k] = st['upstream'][k]
            open(os.path.join(WORK, 'changed'), 'w').write(' · '.join(report))   # علامة للخادم الآلي: انشر
            st['last_ok'] = time.strftime('%Y-%m-%dT%H:%M:%S'); st['last_report'] = report
            log('✔ تمت:', ' · '.join(report)); notify('✔ مزامنة البُراق: ' + ' · '.join(report))
        else:
            log('✔ لا جديد في المصادر'); st['last_check'] = time.strftime('%Y-%m-%dT%H:%M:%S')
        st.pop('last_error', None); save_state(st); return 0
    except Exception as e:
        log('✖ توقفت المزامنة — لم يُنشر شيء جزئي:', e); log(traceback.format_exc().strip().splitlines()[-1])
        st['last_error'] = f'{time.strftime("%Y-%m-%d %H:%M")} {e}'; save_state(st); notify('✖ مزامنة البُراق: ' + str(e)); return 1
    finally:
        try: os.remove(lock)
        except Exception: pass

if __name__ == '__main__': sys.exit(main())
