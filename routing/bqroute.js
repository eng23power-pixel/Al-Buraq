/* 🛣️ BqRoute — محرك حساب المسار داخل الهاتف (البُراق)
   يقرأ ملف شبكة الطرق (BQRG) المبني من OpenStreetMap العراقي، ويحسب أسرع مسار بالسيارة
   بخوارزمية Dijkstra ثنائية الاتجاه على الزمن، مع احترام الاتجاه الواحد. يعمل في Node وفي Web Worker. */
(function (root) {
  'use strict';
  function BqRoute(buf) {
    const dv = new DataView(buf); let o = 0;
    const mg = String.fromCharCode(dv.getUint8(0), dv.getUint8(1), dv.getUint8(2), dv.getUint8(3));
    if (mg !== 'BQRG') throw new Error('bad graph');
    const N = dv.getUint32(8, true), M = dv.getUint32(12, true), NB = dv.getUint32(16, true); o = 20;
    const take = (T, n) => { const a = new T(buf, o, n); o += n * T.BYTES_PER_ELEMENT; o += (4 - o % 4) % 4; return a; };   // عروض بلا نسخ
    const nodes = take(Int32Array, 2 * N), eu = take(Uint32Array, M), ev = take(Uint32Array, M), et = take(Uint32Array, M), el = take(Uint32Array, M);
    const ef = take(Uint8Array, M), en = take(Uint16Array, M), goff = take(Uint32Array, M + 1), geo = take(Uint8Array, goff[M]);
    this.bS = take(Uint8Array, M); this.bE = take(Uint8Array, M);
    const names = new TextDecoder().decode(new Uint8Array(buf, o, NB)).split('\n');
    this.N = N; this.M = M; this.nodes = nodes; this.eu = eu; this.ev = ev; this.et = et; this.el = el; this.ef = ef; this.en = en; this.goff = goff; this.geo = geo; this.names = names;
    // قوائم الجوار: أمامية (للبحث من البداية) وخلفية (من الوجهة). القوس = (عقدة، حافة، اتجاه)
    const fdeg = new Uint32Array(N + 1), bdeg = new Uint32Array(N + 1);
    for (let e = 0; e < M; e++) { const d = ef[e] & 3, u = eu[e], v = ev[e];
      if (d !== 2) { fdeg[u + 1]++; bdeg[v + 1]++; }      // u→v
      if (d !== 1) { fdeg[v + 1]++; bdeg[u + 1]++; } }    // v→u
    for (let i = 0; i < N; i++) { fdeg[i + 1] += fdeg[i]; bdeg[i + 1] += bdeg[i]; }
    const fA = new Uint32Array(fdeg[N]), fE = new Int32Array(fdeg[N]), bA = new Uint32Array(bdeg[N]), bE = new Int32Array(bdeg[N]);
    const fp = fdeg.slice(0, N), bp = bdeg.slice(0, N);
    for (let e = 0; e < M; e++) { const d = ef[e] & 3, u = eu[e], v = ev[e];
      if (d !== 2) { fA[fp[u]] = v; fE[fp[u]++] = e + 1; bA[bp[v]] = u; bE[bp[v]++] = e + 1; }        // +e: مع اتجاه الرسم
      if (d !== 1) { fA[fp[v]] = u; fE[fp[v]++] = -(e + 1); bA[bp[u]] = v; bE[bp[u]++] = -(e + 1); } } // -e: عكسه
    this.fO = fdeg; this.fA = fA; this.fE = fE; this.bO = bdeg; this.bA = bA; this.bE_ = bE;
    // شبكة مكانية للالتقاط (خلايا 0.01° ≈ 1 كم)
    this._grid = null;
    const D = N; this.dF = new Float32Array(D); this.dB = new Float32Array(D); this.pF = new Int32Array(D); this.pB = new Int32Array(D);
    this.sF = new Uint32Array(D); this.sB = new Uint32Array(D); this.stamp = 0;
    this.iF = new Uint8Array(D); this.iB = new Uint8Array(D);   // اتجاه الوصول (أمامي) / اتجاه المغادرة (خلفي) لكل عقدة، 255 = غير معروف
  }
  /* كلفة الانعطاف بالثواني — نفس معادلة OSRM للسيارة (يمين المرور: اليسار يعبر الاتجاه المقابل فيكلّف أكثر)،
     والالتفاف للخلف +20 ث. الجدول بـ 254 خطوة للدورة الكاملة. */
  const TURN = new Float32Array(254);
  for (let i = 0; i < 254; i++) { let a = i / 254 * 360; if (a > 180) a -= 360;   // + يمين ، - يسار
    const ab = Math.abs(a), bias = a < 0 ? 1.075 : 1 / 1.075;
    let p = 7.5 / (1 + Math.exp(-((13 / bias) * ab / 180 - 6.5 * bias)));
    if (ab > 170) p += 20; TURN[i] = p; }
  const P = BqRoute.prototype;
  /* هندسة الحافة كاملة [[lat,lng],...] باتجاه الرسم */
  P.geom = function (e) {
    const n = this.nodes, u = this.eu[e], v = this.ev[e], out = [[n[2 * u] / 1e6, n[2 * u + 1] / 1e6]];
    let a = n[2 * u], b = n[2 * u + 1], i = this.goff[e]; const end = this.goff[e + 1], g = this.geo;
    const rd = () => { let x = 0, s = 0, c; do { c = g[i++]; x += (c & 0x7f) * Math.pow(2, s); s += 7; } while (c & 0x80); return (x % 2) ? -(x + 1) / 2 : x / 2; };
    while (i < end) { a += rd(); b += rd(); out.push([a / 1e6, b / 1e6]); }
    out.push([n[2 * v] / 1e6, n[2 * v + 1] / 1e6]); return out;
  };
  P.grid = function () {
    if (this._grid) return this._grid;
    // فهرس مكاني مضغوط بمصفوفات رقمية (لا كائنات): كل مقطع يُسجَّل في الخلايا التي يغطيها مستطيله.
    // مفتاح الخلية × 2^21 + رقم الحافة ⇒ ترتيب واحد سريع ثم بحث ثنائي عند الالتقاط.
    const C = 100, n = this.nodes, g = this.geo, go = this.goff; let cap = this.M * 4, cnt = 0, P = new Float64Array(cap);
    const add = (k, e) => { if (cnt === cap) { const Q = new Float64Array(cap *= 2); Q.set(P); P = Q; } P[cnt++] = k * 2097152 + e; };
    for (let e = 0; e < this.M; e++) { if (((this.ef[e] >> 2) & 7) === 6) continue;
      let a = n[2 * this.eu[e]], b = n[2 * this.eu[e] + 1], i = go[e]; const end = go[e + 1], v = this.ev[e];
      let pk = -1, py = Math.floor(a / 1e6 * C), px = Math.floor(b / 1e6 * C);
      const rd = () => { let x = 0, s = 0, c; do { c = g[i++]; x += (c & 0x7f) * Math.pow(2, s); s += 7; } while (c & 0x80); return (x % 2) ? -(x + 1) / 2 : x / 2; };
      for (;;) { let na, nb, last = false;
        if (i < end) { na = a + rd(); nb = b + rd(); } else { na = n[2 * v]; nb = n[2 * v + 1]; last = true; }
        const ny = Math.floor(na / 1e6 * C), nx = Math.floor(nb / 1e6 * C);
        for (let y = Math.min(py, ny); y <= Math.max(py, ny); y++) for (let x = Math.min(px, nx); x <= Math.max(px, nx); x++) { const k = y * 100000 + x; if (k !== pk) { add(k, e); pk = k; } }
        a = na; b = nb; py = ny; px = nx; if (last) break; } }
    const S = P.subarray(0, cnt).sort();
    const keys = [], offs = [], ed = new Uint32Array(cnt); let m = 0, lastK = -1, lastE = -1;
    for (let j = 0; j < cnt; j++) { const k = Math.floor(S[j] / 2097152), e = S[j] - k * 2097152;
      if (k !== lastK) { keys.push(k); offs.push(m); lastK = k; lastE = -1; }
      if (e !== lastE) { ed[m++] = e; lastE = e; } }
    offs.push(m);
    return this._grid = { C, keys: Int32Array.from(keys), offs: Uint32Array.from(offs), ed: ed.slice(0, m) };
  };
  P.cell = function (k) { const K = this._grid.keys; let lo = 0, hi = K.length - 1;
    while (lo <= hi) { const mid = (lo + hi) >> 1; if (K[mid] < k) lo = mid + 1; else if (K[mid] > k) hi = mid - 1; else return this._grid.ed.subarray(this._grid.offs[mid], this._grid.offs[mid + 1]); }
    return null; };
  /* أقرب نقطة على أي طريق — {e,t (0..1 على طول الحافة),lat,lng,d (م)} */
  P.snap = function (lat, lng) {
    const G = this.grid(), C = G.C, cy = Math.floor(lat * C), cx = Math.floor(lng * C), k = Math.cos(lat * Math.PI / 180);
    let best = null; const cands = [];
    let maxR = 2;   // نتوسّع حتى نجد طريقاً (حتى ~60 كم في البادية)، ثم حلقة إضافية للتأكد من الأقرب
    for (let r = 0; r <= maxR && r <= 60; r++) {
      if (best && maxR === 2 && r === 2) { /* وُجد مبكراً */ }
      for (let y = cy - r; y <= cy + r; y++) for (let x = cx - r; x <= cx + r; x++) {
        if (r && Math.abs(y - cy) < r && Math.abs(x - cx) < r) continue;
        const a = this.cell(y * 100000 + x); if (!a) continue;
        for (const e of a) { const g = this.geom(e); let acc = 0, tot = 0; const L = [];
          for (let i = 1; i < g.length; i++) { const l = Math.hypot((g[i][0] - g[i - 1][0]) * 111320, (g[i][1] - g[i - 1][1]) * 111320 * k); L.push(l); tot += l; }
          for (let i = 1; i < g.length; i++) {
            const ay = g[i - 1][0] * 111320, ax = g[i - 1][1] * 111320 * k, by = g[i][0] * 111320, bx = g[i][1] * 111320 * k, py = lat * 111320, px = lng * 111320 * k;
            const dx = bx - ax, dy = by - ay, L2 = dx * dx + dy * dy, t = L2 ? Math.max(0, Math.min(1, ((px - ax) * dx + (py - ay) * dy) / L2)) : 0;
            const d = Math.hypot(px - ax - t * dx, py - ay - t * dy);
            if (!best || d < best.d + 1) { const c = { e, d, t: tot ? (acc + t * L[i - 1]) / tot : 0, seg: i - 1, segT: t, lat: (ay + t * dy) / 111320, lng: (ax + t * dx) / (111320 * k) };
              if (!best || d < best.d) { best = c; } cands.push(c); }
            acc += L[i - 1]; } }
      }
      if (!best) maxR = r + 2; 
    }
    if (!best) return null;
    // كل نسخ الطريق عند نفس النقطة (اتجاهان مفصولان عند تقاطع مقيَّد) — بلا تكرار للحافة
    const seen = new Set(); best.all = cands.filter((c) => c.d <= best.d + 1 && !seen.has(c.e) && seen.add(c.e)).slice(0, 6);
    return best;
  };
  /* كومة ثنائية بسيطة */
  function heap(K, V) { let n = 0; return {
    push(k, v) { if (n === K.length) { const K2 = new Float64Array(n * 2), V2 = new Uint32Array(n * 2); K2.set(K); V2.set(V); K = K2; V = V2; }
      let i = n++; while (i) { const p = (i - 1) >> 1; if (K[p] <= k) break; K[i] = K[p]; V[i] = V[p]; i = p; } K[i] = k; V[i] = v; },
    pop() { const v = V[0], k = K[--n], w = V[n]; let i = 0; for (;;) { let c = 2 * i + 1; if (c >= n) break; if (c + 1 < n && K[c + 1] < K[c]) c++; if (K[c] >= k) break; K[i] = K[c]; V[i] = V[c]; i = c; } K[i] = k; V[i] = w; return v; },
    top() { return K[0]; }, get size() { return n; } }; }
  /* أسرع مسار بين نقطتين (زمن الطريق + كلفة الانعطافات). يُرجع {time ث, dist م, coords [[lng,lat]], edges[]} أو null */
  P.route = function (a, b, opt) {
    opt = opt || {};
    const s = this.snap(a.lat, a.lng), t = this.snap(b.lat, b.lng); if (!s || !t) return null;
    // اتجاه السيارة الحالي (عند إعادة الحساب أثناء القيادة): الانطلاق عكسه يكلّف كالالتفاف
    const hd = opt.heading, hpen = (c, fwd) => { if (hd == null || !isFinite(hd)) return 0;
      const g = this.geom(c.e), i = Math.min(c.seg, g.length - 2), k = Math.cos(g[i][0] * Math.PI / 180);
      let br = Math.atan2((g[i + 1][1] - g[i][1]) * k, g[i + 1][0] - g[i][0]) * 180 / Math.PI; if (!fwd) br += 180;
      const d = Math.abs(((br - hd) % 360 + 540) % 360 - 180); return d > 100 ? 40 : 0; };
    const st = ++this.stamp, dF = this.dF, dB = this.dB, pF = this.pF, pB = this.pB, sF = this.sF, sB = this.sB, iF = this.iF, iB = this.iB;
    const bS = this.bS, bE = this.bE, ef = this.ef;
    const HF = heap(new Float64Array(1 << 16), new Uint32Array(1 << 16)), HB = heap(new Float64Array(1 << 16), new Uint32Array(1 << 16));
    const lv = (se) => { const e = Math.abs(se) - 1, x = se > 0 ? bS[e] : bE[e]; return x === 255 ? 255 : (se > 0 ? x : (x + 127) % 254); };   // اتجاه المغادرة
    const ar = (se) => { const e = Math.abs(se) - 1, x = se > 0 ? bE[e] : bS[e]; return x === 255 ? 255 : (se > 0 ? x : (x + 127) % 254); };   // اتجاه الوصول
    const tp = (inb, outb) => (inb === 255 || outb === 255) ? 0 : TURN[(outb - inb + 254) % 254];
    const setF = (v, d, p, br) => { if (sF[v] !== st || d < dF[v]) { sF[v] = st; dF[v] = d; pF[v] = p; iF[v] = br; HF.push(d, v); } };
    const setB = (v, d, p, br) => { if (sB[v] !== st || d < dB[v]) { sB[v] = st; dB[v] = d; pB[v] = p; iB[v] = br; HB.push(d, v); } };
    const SB = 1 << 30, S = s.all, T = t.all;
    S.forEach((c, i) => { const ts = this.et[c.e] / 10, d = ef[c.e] & 3, se = c.e + 1;
      if (d !== 2) setF(this.ev[c.e], (1 - c.t) * ts + hpen(c, true), SB + i, ar(se));
      if (d !== 1) setF(this.eu[c.e], c.t * ts + hpen(c, false), SB + i, ar(-se)); });
    T.forEach((c, i) => { const tt = this.et[c.e] / 10, d = ef[c.e] & 3, se = c.e + 1;
      if (d !== 2) setB(this.eu[c.e], c.t * tt, SB + i, lv(se));
      if (d !== 1) setB(this.ev[c.e], (1 - c.t) * tt, SB + i, lv(-se)); });
    let best = Infinity, meet = -1, settled = 0, same = null;
    for (const a of S) for (const z of T) { if (a.e !== z.e) continue; const d = ef[a.e] & 3, ts = this.et[a.e] / 10;
      if ((z.t >= a.t && d !== 2) || (z.t <= a.t && d !== 1)) { const c = Math.abs(z.t - a.t) * ts; if (c < best) { best = c; same = [a, z]; } } }
    const fO = this.fO, fA = this.fA, fE = this.fE, bO = this.bO, bA = this.bA, et = this.et;
    const tryMeet = (u) => { if (sF[u] !== st || sB[u] !== st) return;
      if (pF[u] < SB && pB[u] < SB && Math.abs(pF[u]) === Math.abs(pB[u])) return;   // لا التفاف عند نقطة اللقاء
      const c = dF[u] + dB[u] + tp(iF[u], iB[u]); if (c < best) { best = c; meet = u; } };
    while (HF.size || HB.size) {
      const mf = HF.size ? HF.top() : Infinity, mb = HB.size ? HB.top() : Infinity;
      if (mf + mb >= best) break;
      if (mf <= mb) { const u = HF.pop(); const du = dF[u]; if (mf > du + 0.01) continue; settled++; tryMeet(u);
        const inF = pF[u] < SB ? Math.abs(pF[u]) : 0, deadF = fO[u + 1] - fO[u] <= 1, ib = iF[u];
        for (let i = fO[u]; i < fO[u + 1]; i++) { const se = fE[i]; if (!deadF && Math.abs(se) === inF) continue;   // لا التفاف للخلف إلا في طريق مسدود
          const e = Math.abs(se) - 1, ob = lv(se), nd = du + et[e] / 10 + tp(ib, ob), v = fA[i];
          if (sF[v] !== st || nd < dF[v]) { sF[v] = st; dF[v] = nd; pF[v] = se; const a2 = ar(se); iF[v] = a2 === 255 ? ib : a2; HF.push(nd, v); } } }
      else { const u = HB.pop(); const du = dB[u]; if (mb > du + 0.01) continue; settled++; tryMeet(u);
        const inB = pB[u] < SB ? Math.abs(pB[u]) : 0, deadB = bO[u + 1] - bO[u] <= 1, obU = iB[u];
        for (let i = bO[u]; i < bO[u + 1]; i++) { const se = this.bE_[i]; if (!deadB && Math.abs(se) === inB) continue;
          const e = Math.abs(se) - 1, ab = ar(se), nd = du + et[e] / 10 + tp(ab, obU), v = bA[i];
          if (sB[v] !== st || nd < dB[v]) { sB[v] = st; dB[v] = nd; pB[v] = se; const l2 = lv(se); iB[v] = l2 === 255 ? obU : l2; HB.push(nd, v); } } }
    }
    if (best === Infinity) return null;
    if (meet < 0 && same) return this._build([], same[0], same[1], true, best, settled);
    const fwd = []; let v = meet; while (pF[v] < SB) { const se = pF[v], e = Math.abs(se) - 1; fwd.push(se); v = se > 0 ? this.eu[e] : this.ev[e]; }
    const sc = S[pF[v] - SB]; fwd.reverse();
    const bwd = []; v = meet; while (pB[v] < SB) { const se = pB[v], e = Math.abs(se) - 1; bwd.push(se); v = se > 0 ? this.ev[e] : this.eu[e]; }
    const tc = T[pB[v] - SB];
    return this._build(fwd.concat(bwd), sc, tc, false, best, settled);
  };
  /* تجميع الهندسة والمسافة (حافة البداية والنهاية جزئيتان) */
  P._build = function (path, s, t, same, time, settled) {
    const n = this.nodes;
    const part = (e, from, to) => { // جزء من الحافة e بين نسبتين — [[lat,lng],...]
      const g = this.geom(e), k = Math.cos(g[0][0] * Math.PI / 180), cum = [0];
      for (let i = 1; i < g.length; i++) cum.push(cum[i - 1] + Math.hypot((g[i][0] - g[i - 1][0]) * 111320, (g[i][1] - g[i - 1][1]) * 111320 * k));
      const T = cum[cum.length - 1] || 1, a = from * T, b = to * T, lo = Math.min(a, b), hi = Math.max(a, b), out = [];
      for (let i = 0; i < g.length; i++) if (cum[i] > lo && cum[i] < hi) out.push(g[i]);
      if (a > b) out.reverse(); return out; };
    // مقاطع المسار: {e, rev, pts[[lat,lng]], len, time} — الأولى والأخيرة جزئيتان
    const segs = [];
    const push = (e, rev, pts, frac) => { if (pts.length < 2) return; segs.push({ e, rev, pts, len: this.el[e] * frac, time: this.et[e] / 10 * frac }); };
    const P0 = [s.lat, s.lng], P1 = [t.lat, t.lng];
    if (same) { push(s.e, t.t < s.t, [P0, ...part(s.e, s.t, t.t), P1], Math.abs(t.t - s.t)); }
    else {
      const f = path[0], l = path[path.length - 1];
      const startNode = f > 0 ? this.eu[f - 1] : this.ev[-f - 1], toU = startNode === this.eu[s.e];
      const sn = [n[2 * startNode] / 1e6, n[2 * startNode + 1] / 1e6];
      push(s.e, toU, [P0, ...part(s.e, s.t, toU ? 0 : 1), sn], toU ? s.t : 1 - s.t);
      for (const se of path) { const e = Math.abs(se) - 1; if (((this.ef[e] >> 2) & 7) === 6) { segs.push({ e, turn: true, pts: [], len: 0, time: this.et[e] / 10 }); continue; }
        const g = this.geom(e); if (se < 0) g.reverse(); push(e, se < 0, g, 1); }
      const endNode = l > 0 ? this.ev[l - 1] : this.eu[-l - 1], fromU = endNode === this.eu[t.e];
      const en = [n[2 * endNode] / 1e6, n[2 * endNode + 1] / 1e6];
      push(t.e, !fromU, [en, ...part(t.e, fromU ? 0 : 1, t.t), P1], fromU ? t.t : 1 - t.t);
    }
    // الإحداثيات ومدة كل جزء منها (annotation.duration كما في OSRM)
    const coords = [], dur = []; let dist = 0;
    for (const sg of segs) { if (sg.turn || !sg.pts.length) continue; dist += sg.len;
      const k = Math.cos(sg.pts[0][0] * Math.PI / 180); let L = 0; const ls = [];
      for (let i = 1; i < sg.pts.length; i++) { const l = Math.hypot((sg.pts[i][0] - sg.pts[i - 1][0]) * 111320, (sg.pts[i][1] - sg.pts[i - 1][1]) * 111320 * k); ls.push(l); L += l; }
      sg.c0 = Math.max(0, coords.length - 1);
      for (let i = 0; i < sg.pts.length; i++) { const p = [sg.pts[i][1], sg.pts[i][0]], q = coords[coords.length - 1];
        if (q && q[0] === p[0] && q[1] === p[1]) continue;
        if (coords.length) dur.push(L ? sg.time * (ls[i - 1] || 0) / L : 0); coords.push(p); } }
    return { time, dist, coords, dur, segs, edges: path, settled, snapS: s.d, snapT: t.d };
  };
  /* 🧭 تعليمات الانعطاف بصيغة OSRM (depart/turn/new name/roundabout/arrive) */
  const brg = (a, b) => { const k = Math.cos(a[0] * Math.PI / 180); return (Math.atan2((b[1] - a[1]) * k, b[0] - a[0]) * 180 / Math.PI + 360) % 360; };
  const outB = (pts) => { let j = 1; while (j < pts.length - 1 && Math.hypot(pts[j][0] - pts[0][0], pts[j][1] - pts[0][1]) < 0.00012) j++; return brg(pts[0], pts[j]); };
  const inB = (pts) => { const L = pts.length - 1; let j = L - 1; while (j > 0 && Math.hypot(pts[j][0] - pts[L][0], pts[j][1] - pts[L][1]) < 0.00012) j--; return brg(pts[j], pts[L]); };
  const modOf = (a) => { const x = Math.abs(a), side = a >= 0 ? 'right' : 'left';
    if (x < 18) return 'straight'; if (x < 45) return 'slight ' + side; if (x < 165) return side; return 'uturn'; };
  /* عدد الطرق الخارجة (غير الدوّار) من عقدة — عبر أقواس الانعطاف إن كانت العقدة مقسومة */
  /* كل الطرق الخارجة فعلياً (غير الدوّار) من التقاطع — بما فيها الممنوعة بقيد انعطاف، فـ«المخرج» مَعلَم يراه السائق.
     العقد المقسومة لقيود الانعطاف تُجمع بموقعها. */
  P.exitsAt = function (node) {
    if (!this._grp) { const g = new Map(), key = (v) => this.nodes[2 * v] + ',' + this.nodes[2 * v + 1];
      for (let e = 0; e < this.M; e++) if (((this.ef[e] >> 2) & 7) === 6) for (const v of [this.eu[e], this.ev[e]]) { const k = key(v); let a = g.get(k); if (!a) g.set(k, a = new Set()); a.add(v); }
      this._grp = { g, key }; }
    const grp = this._grp.g.get(this._grp.key(node)), nodes = grp ? [...grp] : [node], out = [];
    const isRb = (e) => (this.ef[e] >> 5) & 1, isT = (e) => ((this.ef[e] >> 2) & 7) === 6;
    for (const v of nodes) for (let q = this.fO[v]; q < this.fO[v + 1]; q++) { const e = Math.abs(this.fE[q]) - 1; if (!isRb(e) && !isT(e)) out.push(this.names[this.en[e]] || '#' + e); }
    return out; };
  P.steps = function (r) {
    const segs = r.segs.filter((s) => !s.turn && s.pts.length > 1), steps = [], nm = (sg) => this.names[this.en[sg.e]] || '', rb = (sg) => !!((this.ef[sg.e] >> 5) & 1);
    if (!segs.length) return steps;
    const mk = (type, mod, sg, extra) => Object.assign({ distance: 0, duration: 0, name: nm(sg), maneuver: { type, modifier: mod, location: [sg.pts[0][1], sg.pts[0][0]] } }, extra || {});
    let cur = mk('depart', undefined, segs[0]); steps.push(cur);
    for (let i = 0; i < segs.length; i++) { const sg = segs[i];
      if (i > 0) { const pv = segs[i - 1];
        let a = outB(sg.pts) - inB(pv.pts); a = ((a % 360) + 540) % 360 - 180;
        const n0 = nm(pv), n1 = nm(sg), m = modOf(a);
        if (rb(sg) && !rb(pv)) { cur = mk('roundabout', m, sg, { _rb: true, _last: [], _entry: n0 }); cur.maneuver.exit = 0; steps.push(cur); }   // الطريق الذي دخلنا منه لا يُعدّ مخرجاً
        else if (rb(pv) && rb(sg)) { /* داخل الدوّار: مخرج يُعدّ مرة واحدة — فرعا الطريق المزدوج (نفس الاسم) مخرج واحد كما في OSRM */
          const ex = this.exitsAt(pv.rev ? this.eu[pv.e] : this.ev[pv.e]);
          if (ex.length && cur._rb) { const prev = cur._last || []; if (!ex.every((x) => x[0] !== '#' && (prev.includes(x) || x === cur._entry))) cur.maneuver.exit = (cur.maneuver.exit || 0) + 1; cur._last = ex; } }
        else if (rb(pv) && !rb(sg)) { if (cur._rb) { const prev = cur._last || [];
            if (!(n1 && prev.includes(n1))) cur.maneuver.exit = (cur.maneuver.exit || 0) + 1;
            if (!cur.maneuver.exit) cur.maneuver.exit = 1; cur.name = n1; delete cur._rb; delete cur._last; delete cur._entry; } }
        else if (Math.abs(a) >= 40 || (n1 !== n0 && (n1 || Math.abs(a) >= 25))) { cur = mk(Math.abs(a) < 25 ? 'new name' : 'turn', m, sg); cur.maneuver.bearing_before = Math.round(inB(pv.pts)); cur.maneuver.bearing_after = Math.round(outB(sg.pts)); steps.push(cur); }
      }
      cur.distance += sg.len; cur.duration += sg.time; }
    const last = segs[segs.length - 1], lp = last.pts[last.pts.length - 1];
    steps.push({ distance: 0, duration: 0, name: nm(last), maneuver: { type: 'arrive', location: [lp[1], lp[0]] } });
    // ✨ تنقيح عراقي: (1) استدارة عبر فتحة الجزرة = انعطافان بنفس الجهة خلال 60م ⇒ «استدارة كاملة»
    for (let i = 1; i + 1 < steps.length; i++) { const s = steps[i], n = steps[i + 1], sm = s.maneuver.modifier || '', nm2 = n.maneuver.modifier || '';
      const tot = (s.maneuver.bearing_before != null && n.maneuver.bearing_after != null) ? Math.abs(((n.maneuver.bearing_after - s.maneuver.bearing_before) % 360 + 540) % 360 - 180) : 0;
      if (s.maneuver.type === 'turn' && n.maneuver.type === 'turn' && s.distance < 60 && tot > 150 && /left|right/.test(sm) && /left|right/.test(nm2) && /left/.test(sm) === /left/.test(nm2)) {
        s.maneuver.modifier = 'uturn'; s.name = n.name; s.distance += n.distance; s.duration += n.duration; steps.splice(i + 1, 1); } }
    // (2) «تابع» على نفس الاسم يُدمج بما قبله
    for (let i = 1; i < steps.length - 1; i++) { const s = steps[i], p = steps[i - 1];
      if (s.maneuver.type === 'new name' && s.name && s.name === p.name) { p.distance += s.distance; p.duration += s.duration; steps.splice(i--, 1); } }
    // (3) انعطاف بلا اسم (منحدر/وصلة): يأخذ اسم أول طريق مسمّى يقود إليه خلال 1.5 كم ⇒ «انعطف يساراً نحو …»
    for (let i = 1; i < steps.length - 1; i++) { const s = steps[i]; if (s.name) continue;
      let acc = s.distance; for (let j = i + 1; j < steps.length - 1 && acc < 1500; j++) { const nn = steps[j].name; if (nn) { s.name = nn; break; } acc += steps[j].distance; } }
    // (4) أرقام المحلات (مثل 905-37) تُكتب «زقاق 37 (محلة 905)» كما يقرأها العراقي
    for (const s of steps) { const m = /^(\d{3})-(\d{1,3})$/.exec(s.name || ''); if (m) s.name = 'زقاق ' + m[2] + ' (محلة ' + m[1] + ')'; }
    for (const s of steps) { delete s._rb; delete s._last; delete s._entry; s.distance = Math.round(s.distance * 10) / 10; s.duration = Math.round(s.duration * 10) / 10; }
    return steps;
  };
  /* 🔌 واجهة مطابقة لـ OSRM: pts=[{lat,lng},...] ⇒ {code:'Ok',routes:[{distance,duration,geometry,legs}]} */
  P.osrm = function (pts, opt) {
    opt = opt || {}; const legs = []; let coords = [], D = 0, T = 0;
    for (let i = 0; i + 1 < pts.length; i++) {
      const r = this.route(pts[i], pts[i + 1], { heading: i === 0 ? opt.heading : null }); if (!r) return { code: 'NoRoute' };
      if (r.snapS > 1500 || r.snapT > 1500) return { code: 'NoSegment' };
      const c = coords.length ? r.coords.slice(1) : r.coords; coords = coords.concat(c);
      legs.push({ distance: r.dist, duration: r.time, steps: this.steps(r), annotation: { duration: r.dur } }); D += r.dist; T += r.time; }
    return { code: 'Ok', engine: 'bq', routes: [{ distance: D, duration: T, geometry: { type: 'LineString', coordinates: coords }, legs }] };
  };
  if (typeof module !== 'undefined' && module.exports) module.exports = BqRoute; else root.BqRoute = BqRoute;
})(typeof self !== 'undefined' ? self : this);
