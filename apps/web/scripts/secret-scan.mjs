import fs from 'node:fs';
import path from 'node:path';
import { execSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const appDir = path.resolve(__dirname, '..');
const repoRoot = path.resolve(__dirname, '..', '..', '..');
const nextDir = path.resolve(appDir, '.next');

const TEST_BUILD_JWT_SECRET = process.env.TEST_BUILD_JWT_SECRET || 'mock_jwt_secret_xyz123_do_not_leak';
const TEST_BUILD_DB_URL = process.env.TEST_BUILD_DB_URL || 'postgresql://mock_user:mock_secret_xyz123@mock-db.invalid:5432/mock_db';

// Build with unique mock secrets injected into environment (M-7)
console.log('Building Next.js app with injected mock secret environment variables...');
execSync('npm run build -w @bdm/web', {
  cwd: repoRoot,
  env: {
    ...process.env,
    JWT_SECRET: TEST_BUILD_JWT_SECRET,
    DATABASE_URL: TEST_BUILD_DB_URL,
    TEST_BUILD_JWT_SECRET,
    TEST_BUILD_DB_URL,
  },
  stdio: 'inherit',
});

if (!fs.existsSync(nextDir)) {
  console.error(`ERROR: .next directory not found at ${nextDir}.`);
  process.exit(1);
}

const FORBIDDEN_PATTERNS = [
  { name: 'Injected mock JWT_SECRET value', regex: new RegExp(TEST_BUILD_JWT_SECRET.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')) },
  { name: 'Injected mock DATABASE_URL value', regex: new RegExp(TEST_BUILD_DB_URL.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')) },
  { name: 'Injected mock DB password value', regex: /mock_secret_xyz123/ },
  { name: 'Injected mock DB host', regex: /mock-db\.invalid/ },
  { name: 'JWT_SECRET variable name', regex: /JWT_SECRET/i },
  { name: 'DATABASE_URL variable name', regex: /DATABASE_URL/i },
  { name: 'Postgres connection string credentials', regex: /postgres(?:ql)?:\/\/[^@\s]+:[^@\s]+@/i },
];

let scannedFiles = 0;
let leakCount = 0;

function scanDir(dir) {
  const entries = fs.readdirSync(dir, { withFileTypes: true });
  for (const entry of entries) {
    const fullPath = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      scanDir(fullPath);
    } else if (entry.isFile() && (entry.name.endsWith('.js') || entry.name.endsWith('.json') || entry.name.endsWith('.html') || entry.name.endsWith('.map') || entry.name.endsWith('.rsc'))) {
      scannedFiles++;
      const content = fs.readFileSync(fullPath, 'utf8');
      for (const forbidden of FORBIDDEN_PATTERNS) {
        if (forbidden.regex.test(content)) {
          console.error(`LEAK DETECTED in ${path.relative(nextDir, fullPath)}: Matched pattern "${forbidden.name}"`);
          leakCount++;
        }
      }
    }
  }
}

console.log(`Scanning Next.js build output in ${nextDir} for secret leaks...`);
scanDir(nextDir);

if (leakCount > 0) {
  console.error(`Secret scan FAILED: Found ${leakCount} secret leaks in build output.`);
  process.exit(1);
}

console.log(`Secret scan PASSED: Scanned ${scannedFiles} build artifacts, 0 secret leaks found.`);
