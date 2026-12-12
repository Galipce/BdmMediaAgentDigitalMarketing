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
// Spec 0013 / ADR 0004: the model key and the internal ai-engine token live only on the servers.
const TEST_BUILD_ANTHROPIC_KEY = 'sk-ant-mock_anthropic_key_do_not_leak';
const TEST_BUILD_AI_ENGINE_TOKEN = 'mock_ai_engine_token_do_not_leak';
// Spec 0014 / ADR 0005: the Google OAuth client secret and the token encryption key live only in services/api.
const TEST_BUILD_GOOGLE_CLIENT_SECRET = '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_not_leak';
const TEST_BUILD_EXTERNAL_TOKEN_KEY = 'bW9ja19leHRlcm5hbF90b2tlbl9rZXlfZG9fbm90X2w=';
// Spec 0017 / ADR 0008: the media store's access information lives only in services/api.
const TEST_BUILD_MEDIA_S3_SECRET = 'mock_media_s3_secret_do_not_leak';
const TEST_BUILD_MEDIA_S3_KEY_ID = 'mock_media_s3_key_id_do_not_leak';
const TEST_BUILD_MEDIA_S3_ENDPOINT = 'https://mock-media-store.invalid';

// Build with unique mock secrets injected into environment (M-7)
console.log('Building Next.js app with injected mock secret environment variables...');
execSync('npm run build -w @bdm/web', {
  cwd: repoRoot,
  env: {
    ...process.env,
    JWT_SECRET: TEST_BUILD_JWT_SECRET,
    DATABASE_URL: TEST_BUILD_DB_URL,
    ANTHROPIC_API_KEY: TEST_BUILD_ANTHROPIC_KEY,
    AI_ENGINE_TOKEN: TEST_BUILD_AI_ENGINE_TOKEN,
    GOOGLE_CLIENT_SECRET: TEST_BUILD_GOOGLE_CLIENT_SECRET,
    EXTERNAL_TOKEN_KEY: TEST_BUILD_EXTERNAL_TOKEN_KEY,
    MEDIA_S3_SECRET_ACCESS_KEY: TEST_BUILD_MEDIA_S3_SECRET,
    MEDIA_S3_ACCESS_KEY_ID: TEST_BUILD_MEDIA_S3_KEY_ID,
    MEDIA_S3_ENDPOINT: TEST_BUILD_MEDIA_S3_ENDPOINT,
    MEDIA_S3_BUCKET: 'mock-media-bucket-do-not-leak',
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
  { name: 'Injected mock ANTHROPIC_API_KEY value', regex: /mock_anthropic_key_do_not_leak/ },
  { name: 'Injected mock AI_ENGINE_TOKEN value', regex: /mock_ai_engine_token_do_not_leak/ },
  { name: 'ANTHROPIC_API_KEY variable name', regex: /ANTHROPIC_API_KEY/ },
  { name: 'AI_ENGINE_TOKEN variable name', regex: /AI_ENGINE_TOKEN/ },
  { name: 'Anthropic key shape', regex: /sk-ant-[A-Za-z0-9_-]{8,}/ },
  { name: 'Injected mock GOOGLE_CLIENT_SECRET value', regex: /mock_google_client_secret_do_not_leak/ },
  { name: 'Injected mock EXTERNAL_TOKEN_KEY value', regex: /bW9ja19leHRlcm5hbF90b2tlbl9rZXlfZG9fbm90X2w/ },
  { name: 'GOOGLE_CLIENT_SECRET variable name', regex: /GOOGLE_CLIENT_SECRET/ },
  { name: 'EXTERNAL_TOKEN_KEY variable name', regex: /EXTERNAL_TOKEN_KEY/ },
  { name: 'Google client secret shape', regex: /GOCSPX-[A-Za-z0-9_-]{8,}/ },
  { name: 'Injected mock MEDIA_S3_SECRET_ACCESS_KEY value', regex: /mock_media_s3_secret_do_not_leak/ },
  { name: 'Injected mock MEDIA_S3_ACCESS_KEY_ID value', regex: /mock_media_s3_key_id_do_not_leak/ },
  { name: 'Injected mock MEDIA_S3_ENDPOINT value', regex: /mock-media-store.invalid/ },
  { name: 'Injected mock MEDIA_S3_BUCKET value', regex: /mock-media-bucket-do-not-leak/ },
  { name: 'MEDIA_S3_ variable names', regex: /MEDIA_S3_/ },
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
