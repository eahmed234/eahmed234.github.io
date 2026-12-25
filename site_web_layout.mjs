// site_web_layout.mjs — where each entry sits on the map of connections (run by site_web.py during the build).
//
// Reads {"n": <number of entries>, "e": [[a, b, both], …]} on stdin and writes [[x, y], …] on stdout, in a
// square of about ±1000. Linked entries pull together (more strongly when each links to the other, less when
// both are linked to nearly everything), all entries push apart, and circles are kept from overlapping.
// The random start is seeded, so the same links always give the same map.
import fs from "fs";

const { n, e } = JSON.parse(fs.readFileSync(0, "utf8"));
const STEPS = 900;
let seed = 7;
const rnd = () => ((seed = (seed * 16807) % 2147483647) - 1) / 2147483646;

const deg = new Float64Array(n);
for (const [a, b] of e) { deg[a]++; deg[b]++; }
const pull = e.map(([a, b, both]) => (both ? 2.2 : 0.6) / Math.pow(Math.min(deg[a], deg[b]), 0.45));
const r = Array.from(deg, (d) => 4 + 1.5 * Math.sqrt(d));
const x = Array.from({ length: n }, () => (rnd() + rnd() + rnd() - 1.5) * 600);
const y = Array.from({ length: n }, () => (rnd() + rnd() + rnd() - 1.5) * 600);
const fx = new Float64Array(n), fy = new Float64Array(n);

for (let t = 0; t < STEPS; t++) {
  const limit = 18 * (1 - t / STEPS) + 0.4;
  fx.fill(0); fy.fill(0);
  for (let i = 0; i < n; i++) {
    for (let j = i + 1; j < n; j++) {
      const dx = x[i] - x[j], dy = y[i] - y[j], d2 = dx * dx + dy * dy + 30, base = 5200 / d2;
      const onI = base * (1 + r[j] / 14), onJ = base * (1 + r[i] / 14);
      fx[i] += dx * onI; fy[i] += dy * onI; fx[j] -= dx * onJ; fy[j] -= dy * onJ;
      if (t > 550) {
        const d = Math.sqrt(d2), over = r[i] + r[j] + 3 - d;
        if (over > 0) { const f = (6 * over) / d; fx[i] += dx * f; fy[i] += dy * f; fx[j] -= dx * f; fy[j] -= dy * f; }
      }
    }
  }
  e.forEach(([a, b], k) => {
    const f = pull[k] * 0.32, dx = (x[a] - x[b]) * f, dy = (y[a] - y[b]) * f;
    fx[a] -= dx; fy[a] -= dy; fx[b] += dx; fy[b] += dy;
  });
  for (let i = 0; i < n; i++) {
    const gx = fx[i] - x[i] * 0.35, gy = fy[i] - y[i] * 0.35, m = Math.hypot(gx, gy) + 1e-9, s = Math.min(m, limit) / m;
    x[i] += gx * s; y[i] += gy * s;
  }
}
const mean = (v) => v.reduce((s, q) => s + q, 0) / (n || 1), mx = mean(x), my = mean(y);
const far = [...x.map((v) => Math.abs(v - mx)), ...y.map((v) => Math.abs(v - my))].sort((p, q) => p - q);
const scale = 1000 / (far[Math.floor(far.length * 0.99)] || 1);
process.stdout.write(JSON.stringify(x.map((v, i) => [Math.round((v - mx) * scale), Math.round((y[i] - my) * scale)])));
