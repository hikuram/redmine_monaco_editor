// Build into a temporary directory first. Do not replace deployed assets on a
// failed build; distribute the complete versioned directory only on success.
import { build } from 'vite';
import { cp, mkdir, readFile, readdir, rename, rm, stat, writeFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import { join } from 'node:path';

const root = fileURLToPath(new URL('../', import.meta.url));
const pkg = JSON.parse(await readFile(join(root, 'package.json'), 'utf8'));
const packageDir = join(root, 'node_modules', 'monaco-editor');
const installed = JSON.parse(await readFile(join(packageDir, 'package.json'), 'utf8'));
const expected = pkg.dependencies['monaco-editor'];
if (installed.version !== expected) throw new Error(`Expected Monaco ${expected}, found ${installed.version}`);
const source = await readFile(join(root, 'assets/javascripts/monaco_editor.js'), 'utf8');
if (!source.includes(`var MONACO_VERSION = '${expected}';`)) {
  throw new Error('Update MONACO_VERSION in monaco_editor.js to match package.json');
}
const stage = join(root, '.monaco-build');
const dest = join(root, 'public_dist', 'monaco', expected);
const backup = `${dest}.previous`;
await build({ configFile: join(root, 'frontend', 'vite.config.mjs') });
for (const file of ['monaco.js', 'monaco.css']) {
  if (!(await stat(join(stage, file))).size) throw new Error(`Missing/empty build asset: ${file}`);
}
const notices = (await readdir(packageDir)).filter(name => /^(license(?:\.txt|\.md)?|thirdpartynotices(?:\.txt|\.md)?)$/i.test(name));
if (!notices.some(name => /^license/i.test(name))) throw new Error('Missing Monaco LICENSE');
if (!notices.some(name => /^thirdpartynotices/i.test(name))) throw new Error('Missing Monaco third-party notices; inspect the npm package before distribution');
for (const file of notices) await cp(join(packageDir, file), join(stage, file));
await writeFile(join(stage, 'build-info.json'), JSON.stringify({ monaco: installed.version, vite: pkg.devDependencies.vite, entry: 'monaco.js', css: 'monaco.css' }, null, 2) + '\n');
await mkdir(join(root, 'public_dist', 'monaco'), { recursive: true });
await rm(backup, { recursive: true, force: true });
let moved = false;
try {
  await rename(dest, backup);
  moved = true;
} catch (error) {
  if (error.code !== 'ENOENT') throw error;
}
try {
  await rename(stage, dest);
} catch (error) {
  if (moved) await rename(backup, dest);
  throw error;
}
await rm(backup, { recursive: true, force: true });
console.log(`Monaco ${expected} built: ${dest}`);
