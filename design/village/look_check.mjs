// Every check of how the island looks, one after the other, on the built TV page:
//   node design/village/look_check.mjs
// Run it after any change to theme 78. Each check below guards one thing the
// look lane made beautiful (the sun, the sea, the lamps, the stone walk, the grass, the
// cliffs, the boats). The gate runs none of them, so this is the one place that does.
// It prints each check's last line and ends with "all clear", or exits 1.
import {spawnSync} from 'node:child_process';
import {dirname, join} from 'node:path';
import {fileURLToPath} from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
export const CHECKS = ['sun_check.mjs', 'sea_check.mjs', 'lamp_check.mjs', 'quay_check.mjs', 'cliff_check.mjs', 'grass_check.mjs', 'rock_check.mjs', 'dots_check.mjs', 'boat_check.mjs', 'glint_check.mjs', 'bollard_check.mjs', 'slope_check.mjs'];

let wrong = 0;
for (const name of CHECKS) {
  const run = spawnSync(process.execPath, [join(here, name)], {encoding: 'utf8'});
  const out = (run.stdout + run.stderr).trim().split('\n');
  const ok = run.status === 0 && out.at(-1) === 'all clear';
  if (!ok) wrong++;
  console.log(`${ok ? 'clear' : 'WRONG'} ${name}: ${out.at(-1)}`);
  if (!ok) for (const line of out.filter(l => l.startsWith('WRONG'))) console.log('  ' + line);
}
console.log(wrong ? `${wrong} wrong` : 'all clear');
process.exit(wrong ? 1 : 0);
