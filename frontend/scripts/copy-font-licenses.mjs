// Include the original OFL notices alongside the bundled webfont assets.
import { mkdir, copyFile } from 'node:fs/promises';
import { join } from 'node:path';
const families = ["inter","geist","dm-sans","manrope","plus-jakarta-sans","ibm-plex-sans"];
const destination = 'dist/font-licenses';
await mkdir(destination, { recursive: true });
for (const family of families) {
  await copyFile(join('node_modules','@fontsource-variable',family,'LICENSE'),join(destination,`${family}.txt`));
}
