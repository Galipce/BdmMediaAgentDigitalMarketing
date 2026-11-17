import { spawn, execSync } from 'node:child_process';
import { createRequire } from 'node:module';
import net from 'node:net';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const require = createRequire(import.meta.url);
const nextBin = require.resolve('next/dist/bin/next');
const scriptDir = path.dirname(fileURLToPath(import.meta.url));
const appDir = path.resolve(scriptDir, '..');

async function getAvailablePort() {
  return new Promise((resolve, reject) => {
    const s = net.createServer();
    s.listen(0, '127.0.0.1', () => {
      const port = s.address().port;
      s.close((err) => (err ? reject(err) : resolve(port)));
    });
    s.on('error', reject);
  });
}

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

async function main() {
  const port = await getAvailablePort();
  console.log(`Starting production Next.js on port ${port}...`);

  let child = null;
  try {
    child = spawn(process.execPath, [nextBin, 'start', '-p', String(port)], {
      cwd: appDir,
      stdio: ['ignore', 'pipe', 'pipe'],
      detached: process.platform !== 'win32'
    });

    child.stdout.on('data', (d) => process.stdout.write(`[next] ${d}`));
    child.stderr.on('data', (d) => process.stderr.write(`[next-err] ${d}`));

    const url = `http://127.0.0.1:${port}/`;
    const requiredTexts = [
      'Marka Brief Paneli',
      'AI Kanca & Story Stüdyosu',
      'Ses Kontrollü Video Editörü'
    ];

    const startTime = Date.now();
    const timeoutMs = 60000;
    let html = null;

    while (Date.now() - startTime < timeoutMs) {
      try {
        const res = await fetch(url);
        if (res.status === 200) {
          html = await res.text();
          break;
        }
      } catch (e) {
        // server not ready yet
      }
      await sleep(500);
    }

    if (!html) {
      throw new Error(`Smoke test timed out waiting for ${url} (60s)`);
    }

    console.log('Home page returned 200 OK. Verifying tabs...');
    const decodedHtml = html.replace(/&amp;/g, '&');
    for (const text of requiredTexts) {
      if (!decodedHtml.includes(text)) {
        throw new Error(`Smoke verification failed: text "${text}" not found in HTML response.`);
      }
      console.log(`✔ Found: "${text}"`);
    }

    console.log('Smoke test PASSED!');
  } finally {
    if (child && child.pid) {
      console.log(`Terminating Next.js process (pid ${child.pid})...`);
      if (process.platform === 'win32') {
        try {
          execSync(`taskkill /pid ${child.pid} /T /F`, { stdio: 'ignore' });
        } catch (e) {}
      } else {
        try {
          process.kill(-child.pid, 'SIGKILL');
        } catch (e) {
          try { child.kill('SIGKILL'); } catch (e2) {}
        }
      }
    }
  }
}

main().catch((err) => {
  console.error('Smoke test ERROR:', err.message);
  process.exit(1);
});
