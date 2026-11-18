import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const nextDir = path.resolve(__dirname, '..', '.next');

if (!fs.existsSync(nextDir)) {
  console.error(`ERROR: .next directory not found at ${nextDir}. Run "npm run build -w @bdm/web" first.`);
  process.exit(1);
}

const FORBIDDEN_PATTERNS = [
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
    } else if (entry.isFile() && (entry.name.endsWith('.js') || entry.name.endsWith('.json') || entry.name.endsWith('.html'))) {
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
