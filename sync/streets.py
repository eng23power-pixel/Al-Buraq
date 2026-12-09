# الشوارع المسمّاة (عربي) — نقطة تمثيلية لكل شارع، وتجميع المقاطع المتجاورة بنفس الاسم (≤ 1.5 كم) في نقطة واحدة
import osmium, json, sys, re, math, collections
AR=re.compile(r'[؀-ۿ]'); NUM=re.compile(r'^[\d\s\-/]+$')
HW={'motorway','trunk','primary','secondary','tertiary','unclassified','residential','living_street','service','motorway_link','trunk_link','primary_link','secondary_link','tertiary_link','pedestrian'}
class H(osmium.SimpleHandler):
    def __init__(s): super().__init__(); s.seg=collections.defaultdict(list)
    def way(s,w):
        t=w.tags; hw=t.get('highway'); nm=t.get('name:ar') or t.get('name')
        if hw not in HW or not nm or not AR.search(nm) or NUM.match(nm): return
        try: ps=[(n.location.lat,n.location.lon) for n in w.nodes if n.location.valid()]
        except Exception: return
        if len(ps)<2: return
        L=sum(math.hypot((ps[i][0]-ps[i-1][0])*111320,(ps[i][1]-ps[i-1][1])*93000) for i in range(1,len(ps)))
        mid=ps[len(ps)//2]; alt=' | '.join(x for x in dict.fromkeys([t.get('name'),t.get('name:en'),t.get('alt_name'),t.get('old_name')]) if x and x!=nm)
        kind='جسر' if t.get('bridge')=='yes' else ('نفق' if t.get('tunnel')=='yes' else ('طريق سريع' if hw in('motorway','trunk') else ('طريق رئيسي' if hw in('primary','secondary') else 'شارع')))
        s.seg[nm].append((mid[0],mid[1],L,kind,alt))
h=H(); h.apply_file(sys.argv[1],locations=True,idx='flex_mem')
out=[]
for nm,segs in h.seg.items():
    segs.sort(key=lambda x:-x[2]); clusters=[]
    for la,lo,L,k,alt in segs:
        for c in clusters:
            if math.hypot((c['la']-la)*111320,(c['lo']-lo)*93000)<1500: c['L']+=L; c['alt']=c['alt'] or alt; break
        else: clusters.append({'la':la,'lo':lo,'L':L,'k':k,'alt':alt})
    for c in clusters:
        if c['L']>=60: out.append([nm,round(c['la'],5),round(c['lo'],5),c['k'],c['alt']])
json.dump(out,open(sys.argv[2],'w'),ensure_ascii=False); print('named streets (clustered)',len(out))
