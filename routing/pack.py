import pickle, struct, sys, zlib, array
D=pickle.load(open(sys.argv[1],'rb')); OUT=sys.argv[2]
lon,lat,E,names=D['lon'],D['lat'],D['E'],D['names']
def vz(buf,x):
    x=(x<<1)^(x>>63)
    while x>=0x80: buf.append((x&0x7f)|0x80); x>>=7
    buf.append(x)
N=len(lon); M=len(E)
nodes=array.array('i',[0]*(2*N))
for i in range(N): nodes[2*i]=round(lat[i]*1e6); nodes[2*i+1]=round(lon[i]*1e6)
import math
bS=array.array('B'); bE_=array.array('B')
def brg(a,b):
    return (math.degrees(math.atan2((b[0]-a[0])*math.cos(math.radians(a[1])),b[1]-a[1]))+360)%360
eu=array.array('I'); ev=array.array('I'); et=array.array('I'); el=array.array('I'); ef=array.array('B'); en=array.array('H' if len(names)<65536 else 'I')
geo=bytearray(); goff=array.array('I',[0])
for (u,v,L,t,d,cl,nm,g,rb) in E:
    eu.append(u); ev.append(v); et.append(t); el.append(round(L)); en.append(nm)
    if cl==6 or len(g)<2 or (g[0]==g[-1] and len(g)==2): bS.append(255); bE_.append(255)
    else:
        # اتجاه الخروج من u والوصول إلى v (يُقاس على أول/آخر ~15م لتجنّب انحرافات صغيرة عند العقدة)
        i=1
        while i<len(g)-1 and abs(g[i][0]-g[0][0])+abs(g[i][1]-g[0][1])<0.00012: i+=1
        j=len(g)-2
        while j>0 and abs(g[j][0]-g[-1][0])+abs(g[j][1]-g[-1][1])<0.00012: j-=1
        bS.append(int(brg(g[0],g[i])/360*254)%254); bE_.append(int(brg(g[j],g[-1])/360*254)%254)
    ef.append((0 if d==0 else (1 if d==1 else 2)) | (cl<<2) | (rb<<5))
    px,py=round(g[0][1]*1e6),round(g[0][0]*1e6)
    for (x,y) in g[1:-1]:
        a,b=round(y*1e6),round(x*1e6); vz(geo,a-px); vz(geo,b-py); px,py=a,b
    goff.append(len(geo))
nb='\n'.join(names).encode()
hdr=struct.pack('<4sIIII',b'BQRG',3,N,M,len(nb))
parts=[hdr,nodes.tobytes(),eu.tobytes(),ev.tobytes(),et.tobytes(),el.tobytes(),ef.tobytes(),en.tobytes(),goff.tobytes(),bytes(geo),bS.tobytes(),bE_.tobytes(),nb]
blob=b''
for x in parts:
    blob+=x
    blob+=b'\0'*((-len(blob))%4)   # محاذاة 4 بايت: يقرأها الهاتف مباشرة بلا نسخ
open(OUT,'wb').write(blob)
print('raw MB %.1f'%(len(blob)/1e6))
for nm,p in zip(['nodes','eu','ev','et','el','ef','en','goff','geo','bS','bE','names'],parts[1:]): print(' %-6s %.1f MB'%(nm,len(p)/1e6))
