import {cp, mkdir, readFile, readdir, rm, writeFile} from 'node:fs/promises';
import {spawnSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import path from 'node:path';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const frontend = path.join(root, 'frontend');
const assets = path.join(frontend, 'assets');
const output = path.join(root, 'dist');
const configuredOrigin = process.env.HEALTHTRACK_API_ORIGIN?.trim() ?? '';

const deploymentBuild = process.argv.includes('--deployment') || Boolean(process.env.VERCEL);
if (deploymentBuild && !configuredOrigin) {
  throw new Error('Vercel 배포에는 HEALTHTRACK_API_ORIGIN이 필요합니다.');
}

let apiOrigin = '';
if (configuredOrigin) {
  const url = new URL(configuredOrigin);
  if (url.username || url.password || url.search || url.hash || !['', '/'].includes(url.pathname)) {
    throw new Error('HEALTHTRACK_API_ORIGIN에는 API 서버의 주소만 입력해 주세요.');
  }
  if (url.protocol !== 'https:' && !(url.protocol === 'http:' && ['localhost', '127.0.0.1'].includes(url.hostname) && !deploymentBuild)) {
    throw new Error('배포용 API 서버 주소는 HTTPS여야 합니다.');
  }
  apiOrigin = url.origin;
}

const html = await readFile(path.join(frontend, 'index.html'), 'utf8');
const assetNames = (await readdir(assets)).filter(name => !name.startsWith('.'));
for (const name of assetNames) {
  if (name.endsWith('.js')) {
    const file = path.join(assets, name);
    const check = spawnSync(process.execPath, ['--check', file], {encoding: 'utf8'});
    if (check.status !== 0) throw new Error(`${name}: ${check.stderr || check.stdout}`);
    const source = await readFile(file, 'utf8');
    for (const [, relative] of source.matchAll(/\b(?:from|import)\s*['"](\.\/[^'"]+)['"]/g)) {
      if (!assetNames.includes(relative.slice(2))) throw new Error(`${name}: 누락된 모듈 ${relative}`);
    }
  }
}
for (const [, name] of html.matchAll(/(?:src|href)="\/assets\/([^"]+)"/g)) {
  if (!assetNames.includes(name)) throw new Error(`index.html: 누락된 파일 ${name}`);
}

await rm(output, {recursive: true, force: true});
await mkdir(path.join(output, 'assets'), {recursive: true});
await cp(path.join(frontend, 'index.html'), path.join(output, 'index.html'));
for (const name of assetNames) {
  if (name !== 'config.js') await cp(path.join(assets, name), path.join(output, 'assets', name));
}
await writeFile(path.join(output, 'assets', 'config.js'), `export const API_ORIGIN = ${JSON.stringify(apiOrigin)};\n`);
console.log(`프론트엔드 빌드 완료: ${assetNames.length}개 에셋`);
