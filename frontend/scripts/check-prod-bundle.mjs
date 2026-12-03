// Falla si el bundle de producción contiene el header de auth de desarrollo o el usuario dev.
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join } from 'node:path';

const forbidden = ['X-Dev-User', 'x-dev-user', process.env.VITE_DEV_USER || 'op_demo'];
const hits = [];
(function walk(dir) {
  for (const f of readdirSync(dir)) {
    const p = join(dir, f);
    if (statSync(p).isDirectory()) walk(p);
    else {
      const t = readFileSync(p, 'utf8');
      for (const w of forbidden) if (t.includes(w)) hits.push(`${p}: ${w}`);
    }
  }
})('dist');
if (hits.length) { console.error('Bundle de producción contiene rastros de auth dev:\n' + hits.join('\n')); process.exit(1); }
console.log('check:prod-bundle OK');
