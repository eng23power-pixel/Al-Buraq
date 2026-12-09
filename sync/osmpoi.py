# استخراج كل الأماكن المسمّاة بالعربية من ملف OSM العراقي (نقاط ومبانٍ ومناطق) مع نوعها
import osmium, json, sys, re
AR=re.compile(r'[؀-ۿ]')
KEYS=['amenity','shop','tourism','healthcare','office','leisure','place','historic','craft','public_transport','railway','aeroway','man_made','building','landuse','natural','sport','club','emergency','military','government','religion']
SKIP_PLACE={'region','state','county','country'}
class H(osmium.SimpleHandler):
    def __init__(s): super().__init__(); s.out=[]
    def take(s,o,lat,lng):
        t=o.tags; nm=t.get('name:ar') or t.get('name')
        if not nm or not AR.search(nm): return
        kind=''
        for k in KEYS:
            v=t.get(k)
            if v and v not in ('yes','no'): kind=k+'='+v; break
            if v=='yes' and k=='building': kind='building'
        if not kind: return
        if t.get('place') in SKIP_PLACE: return
        alt=[t.get(k) for k in ('name','name:en','alt_name','alt_name:ar','old_name','official_name','short_name','loc_name') if t.get(k) and t.get(k)!=nm]
        s.out.append([nm,round(lat,5),round(lng,5),kind,' | '.join(dict.fromkeys(alt))])
    def node(s,n):
        if len(n.tags) and n.location.valid(): s.take(n,n.location.lat,n.location.lon)
    def way(s,w):
        if not len(w.tags) or w.tags.get('highway'): return
        try:
            ps=[(n.location.lat,n.location.lon) for n in w.nodes if n.location.valid()]
        except Exception: return
        if ps: s.take(w,sum(p[0] for p in ps)/len(ps),sum(p[1] for p in ps)/len(ps))
h=H(); h.apply_file(sys.argv[1],locations=True,idx='flex_mem')
json.dump(h.out,open(sys.argv[2],'w'),ensure_ascii=False); print('osm arabic-named places',len(h.out))
