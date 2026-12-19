// site/ig/<日付>/slide-N.html を 1080x1350 の JPEG に変換し、HTMLは消す（Instagram は JPEG を受け付ける）
import { createRequire } from 'node:module';
import fs from 'node:fs';
import path from 'node:path';

const require = createRequire(import.meta.url);
const { chromium } = require('playwright');

const root = path.resolve('site/ig');
if (!fs.existsSync(root)) { console.log('instagram: 画像なし'); process.exit(0); }
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1080, height: 1350 }, deviceScaleFactor: 1 });
let n = 0;
for (const day of fs.readdirSync(root)) {
  const dir = path.join(root, day);
  if (!fs.statSync(dir).isDirectory()) continue;
  for (const f of fs.readdirSync(dir).filter((x) => x.endsWith('.html')).sort()) {
    const src = path.join(dir, f);
    await page.goto('file://' + src);
    await page.screenshot({ path: src.replace(/\.html$/, '.jpg'), type: 'jpeg', quality: 90 });
    fs.unlinkSync(src);
    n++;
  }
}
await browser.close();
console.log(`instagram: ${n}枚をJPEGに変換`);
