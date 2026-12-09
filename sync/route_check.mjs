// فحص شبكة الطرق الجديدة قبل نشرها: نفس المحرك الذي يعمل في الهاتف، 60 مساراً ثابتاً، مقارنة بالشبكة المنشورة.
// الاستعمال: node route_check.mjs <bqroute.js> <new.bqrg> <old.bqrg.gz>
import fs from 'node:fs'; import zlib from 'node:zlib'; import { createRequire } from 'node:module';
const [,, eng, nw, old] = process.argv; const BqRoute = createRequire(import.meta.url)(eng);
const load = f => { let b = fs.readFileSync(f); if (f.endsWith('.gz')) b = zlib.gunzipSync(b); const R = new BqRoute(b.buffer.slice(b.byteOffset, b.byteOffset + b.byteLength)); R.grid(); return R; };
const C=[[33.3006,44.4214],[33.3186,44.3478],[33.3870,44.4630],[30.5085,47.7804],[36.3409,43.1300],[36.1911,44.0091],[31.9960,44.3148],[32.6160,44.0249],[31.9897,44.9254],[32.4682,44.4214],[31.0439,46.2575],[35.4681,44.3922],[33.4258,43.2994],[35.5650,45.4329],[31.8350,47.1449],[32.5059,45.8247]];
let seed = 11; const rnd = () => (seed = (seed * 1103515245 + 12345) % 2147483648) / 2147483648; const P = [];
for (let i = 0; i < 60; i++) { const c = C[Math.floor(rnd() * C.length)], r = i < 40 ? 0.06 : 0; const c2 = i < 40 ? c : C[Math.floor(rnd() * C.length)];
  P.push([[c[0] + (rnd() - .5) * r, c[1] + (rnd() - .5) * r], [c2[0] + (rnd() - .5) * r, c2[1] + (rnd() - .5) * r]]); }
const run = R => P.map(([a, b]) => { const x = R.route({ lat: a[0], lng: a[1] }, { lat: b[0], lng: b[1] }); return x ? x.dist : null; });
let A, B; try { A = run(load(nw)); } catch (e) { console.log('الشبكة الجديدة لا تُحمَّل: ' + e.message); process.exit(2); }
B = old && fs.existsSync(old) ? run(load(old)) : A.map(() => null);
let miss = 0, lost = 0, big = 0; A.forEach((d, i) => { if (d == null) { miss++; if (B[i] != null) lost++; } else if (B[i] != null && Math.abs(d - B[i]) / Math.max(B[i], 500) > 0.15) big++; });
const ok = lost <= 1 && big <= 6 && miss <= 4;
console.log(`فحص المسارات: ${60 - miss}/60 حُسبت · ضاع ${lost} كان يُحسب · فرق >15% في ${big} ⇒ ${ok ? 'مقبول' : 'مرفوض'}`);
process.exit(ok ? 0 : 1);
