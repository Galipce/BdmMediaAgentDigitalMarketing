import { spawn, execSync } from 'node:child_process';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { createRequire } from 'node:module';
import net from 'node:net';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const require = createRequire(import.meta.url);
const nextBin = require.resolve('next/dist/bin/next');
const scriptDir = path.dirname(fileURLToPath(import.meta.url));
const appDir = path.resolve(scriptDir, '..');

let globalChild = null;

function terminateChild(child) {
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

process.once('SIGINT', () => {
  terminateChild(globalChild);
  process.exit(130);
});

process.once('SIGTERM', () => {
  terminateChild(globalChild);
  process.exit(143);
});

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

function assertNoProhibitedSecretsInWebConfig() {
  const prohibited = ['JWT_SECRET', 'DATABASE_URL'];

  // 1. Check all apps/web/.env* files (L-2)
  const entries = fs.readdirSync(appDir);
  for (const file of entries) {
    if (file.startsWith('.env')) {
      const fullPath = path.join(appDir, file);
      if (fs.statSync(fullPath).isFile()) {
        const content = fs.readFileSync(fullPath, 'utf8');
        for (const secret of prohibited) {
          if (content.includes(secret)) {
            assert.fail(`Prohibited secret key "${secret}" found in ${file}`);
          }
        }
      }
    }
  }

  // 2. Check all apps/web/next.config.{js,mjs,cjs,ts} files (L-2, I-1)
  const configNames = ['next.config.js', 'next.config.mjs', 'next.config.cjs', 'next.config.ts'];
  const foundConfigs = configNames
    .map((name) => path.join(appDir, name))
    .filter((fullPath) => fs.existsSync(fullPath));

  if (foundConfigs.length === 0) {
    assert.fail(`No next.config file found in ${appDir} (checked ${configNames.join(', ')})`);
  }

  const configSections = ['env', 'serverRuntimeConfig', 'publicRuntimeConfig'];
  for (const configPath of foundConfigs) {
    const configContent = fs.readFileSync(configPath, 'utf8');
    const baseName = path.basename(configPath);
    for (const section of configSections) {
      for (const secret of prohibited) {
        const pattern = new RegExp(`${section}[\\s\\S]*?${secret}`, 'm');
        if (pattern.test(configContent)) {
          assert.fail(`Prohibited secret "${secret}" exposed in ${baseName} under "${section}"`);
        }
      }
    }
  }
}

async function main() {
  // Static security audit: ensure JWT_SECRET and DATABASE_URL are not in web env/config (L-2)
  assertNoProhibitedSecretsInWebConfig();

  const port = await getAvailablePort();
  console.log(`Starting production Next.js on port ${port}...`);

  const childEnv = { ...process.env };
  delete childEnv.JWT_SECRET;
  delete childEnv.DATABASE_URL;
  delete childEnv.TEST_BUILD_JWT_SECRET;
  delete childEnv.TEST_BUILD_DB_URL;

  try {
    globalChild = spawn(process.execPath, [nextBin, 'start', '-H', '127.0.0.1', '-p', String(port)], {
      cwd: appDir,
      env: childEnv,
      stdio: ['ignore', 'pipe', 'pipe'],
      detached: process.platform !== 'win32'
    });

    let earlyExitError = null;
    globalChild.on('exit', (code, signal) => {
      if (code !== null || signal) {
        earlyExitError = new Error(`Next.js process exited unexpectedly with code ${code ?? signal}`);
      }
    });

    globalChild.stdout.on('data', (d) => process.stdout.write(`[next] ${d}`));
    globalChild.stderr.on('data', (d) => process.stderr.write(`[next-err] ${d}`));

    const url = `http://127.0.0.1:${port}/`;
    const requiredTexts = [
      'Giriş yap',
      'E-posta',
      'Parola'
    ];

    const startTime = Date.now();
    const timeoutMs = 60000;
    let redirected = false;
    let html = null;

    while (Date.now() - startTime < timeoutMs) {
      if (earlyExitError) {
        throw earlyExitError;
      }
      const remainingMs = timeoutMs - (Date.now() - startTime);
      if (remainingMs <= 0) break;
      const reqTimeout = Math.min(5000, remainingMs);

      try {
        // First check: Unauthenticated GET / must redirect to /giris (AC-12 / AC-17)
        const redirectRes = await fetch(url, {
          redirect: 'manual',
          signal: AbortSignal.timeout(reqTimeout)
        });
        if (redirectRes.status === 307 || redirectRes.status === 302 || redirectRes.status === 308) {
          const location = redirectRes.headers.get('location') || '';
          if (location.includes('/giris')) {
            redirected = true;
          }
        }

        // Follow redirect or fetch /giris to verify login page texts
        const res = await fetch(url, {
          redirect: 'follow',
          signal: AbortSignal.timeout(reqTimeout)
        });
        if (res.status === 200) {
          html = await res.text();
          break;
        }
      } catch (e) {
        // server not ready yet or request timed out
      }
      await sleep(500);
    }

    if (!redirected) {
      throw new Error(`Smoke verification failed: Unauthenticated request to ${url} did not redirect to /giris.`);
    }
    console.log('✔ Unauthenticated / redirects to /giris');

    if (!html) {
      if (earlyExitError) throw earlyExitError;
      throw new Error(`Smoke test timed out waiting for ${url} (60s)`);
    }

    console.log('Login page returned 200 OK. Verifying form elements...');
    const decodedHtml = html.replace(/&amp;/g, '&');
    for (const text of requiredTexts) {
      if (!decodedHtml.includes(text)) {
        throw new Error(`Smoke verification failed: text "${text}" not found in HTML response.`);
      }
      console.log(`✔ Found: "${text}"`);
    }

    console.log('Smoke test PASSED!');
  } finally {
    terminateChild(globalChild);
    globalChild = null;
  }
}

main().catch((err) => {
  console.error('Smoke test ERROR:', err.message);
  process.exit(1);
});
