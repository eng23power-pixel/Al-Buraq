# 🛣️ بناء شبكة طرق البُراق من ملف OpenStreetMap العراقي — للحساب داخل الهاتف
import osmium, math, struct, sys, json, collections, array, re
PBF=sys.argv[1]; OUT=sys.argv[2]
SPEED={'motorway':90,'motorway_link':45,'trunk':85,'trunk_link':40,'primary':65,'primary_link':30,'secondary':55,'secondary_link':25,
       'tertiary':40,'tertiary_link':20,'unclassified':25,'residential':25,'living_street':10,'service':15}
CLASS={'motorway':0,'motorway_link':0,'trunk':1,'trunk_link':1,'primary':2,'primary_link':2,'secondary':3,'secondary_link':3,'tertiary':4,'tertiary_link':4}
NOACC={'no','private','agricultural','forestry','delivery','emergency','military'}
def maxsp(t):
    v=t.get('maxspeed'); 
    if not v: return None
    m=re.match(r'\s*(\d+)',v); 
    if not m: return None
    s=int(m.group(1)); 
    if 'mph' in v: s=int(s*1.609)
    return s if 5<=s<=140 else None
class W(osmium.SimpleHandler):
    def __init__(s): super().__init__(); s.ways=[]; s.use=collections.Counter(); s.names={}; s.nl=['']; s.rest=[]
    def relation(s,r):
        t=r.tags
        if t.get('type')!='restriction': return
        if t.get('except') and ('motorcar' in t.get('except')): return
        k=t.get('restriction') or t.get('restriction:motorcar')
        if not k: return
        fr=[m.ref for m in r.members if m.type=='w' and m.role=='from']; to=[m.ref for m in r.members if m.type=='w' and m.role=='to']
        via=[m.ref for m in r.members if m.type=='n' and m.role=='via']
        if len(fr)==1 and len(to)>=1 and len(via)==1: s.rest.append((k,fr[0],to,via[0]))
    def way(s,w):
        t=w.tags; hw=t.get('highway')
        if hw not in SPEED: return
        if hw=='service' and t.get('service')=='emergency_access': return
        # تسلسل صلاحيات المرور كما في OSRM: الأخص أولاً (motorcar ثم motor_vehicle ثم vehicle ثم access)
        acc=None
        for k in ('motorcar','motor_vehicle','vehicle','access'):
            if t.get(k): acc=t.get(k); break
        if acc in ('no','agricultural','forestry','emergency','psv','customers','private','delivery','destination','military'): return
        if hw=='construction' or t.get('area')=='yes' or t.get('impassable')=='yes' or t.get('smoothness')=='impassable': return
        ow=t.get('oneway'); jn=t.get('junction')
        d=0
        if ow in ('yes','1','true'): d=1
        elif ow=='-1': d=-1
        elif ow!='no' and (hw=='motorway' or jn in('roundabout','circular')): d=1   # كما في OSRM: الوصلات بلا وسم ذات اتجاهين
        sp=SPEED[hw]; m=maxsp(t)
        if m: sp=min(m*0.8, sp*1.3) if hw not in('residential','service','living_street','unclassified') else min(m*0.7,sp)
        SURF={'cement':80,'compacted':80,'fine_gravel':80,'paving_stones':60,'metal':60,'bricks':60,'grass':40,'wood':40,'sett':40,'grass_paver':40,'gravel':40,'unpaved':40,'ground':40,'dirt':40,'pebblestone':40,'tartan':40,'cobblestone':30,'clay':30,'earth':20,'stone':20,'rocky':20,'sand':20,'mud':10}
        SMOO={'intermediate':80,'bad':40,'very_bad':20,'horrible':10,'very_horrible':5}
        for cap in (SURF.get(t.get('surface')),SMOO.get(t.get('smoothness'))):
            if cap: sp=min(sp,cap)
        if hw=='service' and t.get('service') in ('parking_aisle','parking','driveway','alley','drive-through','drive-thru'): sp*=0.5
        nm=t.get('name:ar') or t.get('name') or t.get('ref') or ''
        if nm not in s.names: s.names[nm]=len(s.nl); s.nl.append(nm)
        try: pts=[(n.ref,n.location.lon,n.location.lat) for n in w.nodes if n.location.valid()]
        except osmium.InvalidLocationError: return
        if len(pts)<2: return
        for i,p in enumerate(pts): s.use[p[0]]+= 2 if i in (0,len(pts)-1) else 1
        s.ways.append((pts,d,sp,CLASS.get(hw,5),s.names[nm],1 if jn in('roundabout','circular') else 0,w.id))
h=W(); h.apply_file(PBF,locations=True,idx='flex_mem')
print('car ways',len(h.ways),'names',len(h.nl))
R=6371008.8
def hv(a,b):
    la1,la2=math.radians(a[2]),math.radians(b[2]); dl=math.radians(b[1]-a[1])
    x=math.sin((la2-la1)/2)**2+math.cos(la1)*math.cos(la2)*math.sin(dl/2)**2; return 2*R*math.asin(math.sqrt(x))
nid={}; nlon=array.array('d'); nlat=array.array('d')
def node(p):
    i=nid.get(p[0])
    if i is None: i=nid[p[0]]=len(nlon); nlon.append(p[1]); nlat.append(p[2])
    return i
E=[]  # (u,v,len_m,time_ds,dir,cls,name,geom,rb)
for pts,d,sp,cl,nm,rb,wid in h.ways:
    st=0
    for i in range(1,len(pts)):
        if h.use[pts[i][0]]>=2 or i==len(pts)-1:
            seg=pts[st:i+1]; L=sum(hv(seg[k],seg[k+1]) for k in range(len(seg)-1))
            if L>0.1: E.append((node(seg[0]),node(seg[-1]),L,max(1,round(L/(sp/3.6)*10)),d,cl,nm,[(q[1],q[2]) for q in seg],rb,wid))
            st=i
print('junction nodes',len(nlon),'edges',len(E))
# ── منع الانعطاف (no_* / only_*) عند العقد: كل عقدة مقيَّدة تُقسم إلى نسخة «دخول» لكل طريق قادم
#    ونسخة «خروج» لكل طريق مغادر، وتُوصل بأقواس انعطاف مسموحة فقط. لا قوس من دخول إلى دخول
#    فلا يمكن الالتفاف على المنع.
RN={}   # via osm node -> list of (kind, from_way, [to_ways])
for k,fr,to,via in h.rest:
    if via in nid: RN.setdefault(nid[via],[]).append((k,fr,to))
inc=collections.defaultdict(list)    # restricted node -> edge indices touching it
for i,e in enumerate(E):
    if e[0] in RN: inc[e[0]].append(i)
    if e[1] in RN and e[1]!=e[0]: inc[e[1]].append(i)
IN={}; OUTN={}
def newnode(n):
    nlon.append(nlon[n]); nlat.append(nlat[n]); return len(nlon)-1
def inn(e,n):
    k=(e,n)
    if k not in IN: IN[k]=newnode(n)
    return IN[k]
def outn(e,n):
    k=(e,n)
    if k not in OUTN: OUTN[k]=newnode(n)
    return OUTN[k]
touched=set(i for v in inc.values() for i in v)
NE=[]
for i,e in enumerate(E):
    if i not in touched: NE.append(e); continue
    u,v,L,t,d,cl,nm,g,rb,wid=e
    if d!=-1:   # u→v
        a=outn(i,u) if u in RN else u; b=inn(i,v) if v in RN else v; NE.append((a,b,L,t,1,cl,nm,g,rb,wid))
    if d!=1:    # v→u (نحفظ الهندسة كما هي ونعلّم الاتجاه -1)
        a=inn(i,u) if u in RN else u; b=outn(i,v) if v in RN else v; NE.append((a,b,L,t,-1,cl,nm,g,rb,wid))
nturn=0; nban=0
for n,rl in RN.items():
    ins=[k[0] for k in IN if k[1]==n]; outs=[k[0] for k in OUTN if k[1]==n]
    wayof=lambda ei: E[ei][9]
    for ei in ins:
        for fo in outs:
            ok=True
            for kind,fr,to in rl:
                if wayof(ei)!=fr: continue
                if kind.startswith('no_') and wayof(fo) in to: ok=False
                if kind.startswith('only_') and wayof(fo) not in to: ok=False
            if ei==fo and ok and len(outs)>1: pen=300   # التفاف للخلف: مسموح بكلفة 30 ث
            else: pen=0
            if not ok: nban+=1; continue
            NE.append((IN[(ei,n)],OUTN[(fo,n)],0.0,pen,1,6,0,[(nlon[n],nlat[n]),(nlon[n],nlat[n])],0,0)); nturn+=1
E=NE
print('restricted nodes',len(RN),'turn arcs',nturn,'banned turns',nban)
# largest connected component (undirected)
par=list(range(len(nlon)))
def f(x):
    while par[x]!=x: par[x]=par[par[x]]; x=par[x]
    return x
for e in E:
    a,b=f(e[0]),f(e[1])
    if a!=b: par[a]=b
cnt=collections.Counter(f(i) for i in range(len(nlon))); big=cnt.most_common(1)[0][0]
keep=[f(i)==big for i in range(len(nlon))]
print('largest component nodes',cnt[big],'of',len(nlon),'(%.1f%%)'%(100*cnt[big]/len(nlon)))
remap=[-1]*len(nlon); k=0
for i in range(len(nlon)):
    if keep[i]: remap[i]=k; k+=1
WID=[e[9] for e in E if keep[e[0]]]
E=[(remap[e[0]],remap[e[1]])+e[2:9] for e in E if keep[e[0]]]
lon=[nlon[i] for i in range(len(nlon)) if keep[i]]; lat=[nlat[i] for i in range(len(nlat)) if keep[i]]
json.dump({'n':len(lon)},open(OUT+'.meta.json','w'))
# Douglas-Peucker in metres
def dp(g,tol=2.5):
    if len(g)<3: return g
    cl=math.cos(math.radians(g[0][1])); P=[((x-g[0][0])*111320*cl,(y-g[0][1])*111320) for x,y in g]
    keepi=[False]*len(g); keepi[0]=keepi[-1]=True; stack=[(0,len(g)-1)]
    while stack:
        a,b=stack.pop(); ax,ay=P[a]; bx,by=P[b]; dx,dy=bx-ax,by-ay; L2=dx*dx+dy*dy; best=-1; bi=-1
        for i in range(a+1,b):
            px,py=P[i]
            if L2==0: d=math.hypot(px-ax,py-ay)
            else:
                t=max(0,min(1,((px-ax)*dx+(py-ay)*dy)/L2)); d=math.hypot(px-ax-t*dx,py-ay-t*dy)
            if d>best: best=d; bi=i
        if best>tol: keepi[bi]=True; stack+=[(a,bi),(bi,b)]
    return [g[i] for i in range(len(g)) if keepi[i]]
import pickle
raw=sum(len(e[7]) for e in E)
E=[e[:7]+(dp(e[7]),)+e[8:] for e in E]
print('geometry points raw',raw,'-> simplified',sum(len(e[7]) for e in E))
pickle.dump({'lon':lon,'lat':lat,'E':E,'names':h.nl},open(OUT+'.pkl','wb'))
import array as _a; open(OUT+'.wid','wb').write(_a.array('q',WID).tobytes())
print('restrictions parsed',len(h.rest))
