import { spawnSync } from 'node:child_process';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const nextBin = require.resolve('next/dist/bin/next');
const args = process.argv.slice(2);

const result = spawnSync(process.execPath, [nextBin, ...args], {
  stdio: 'inherit',
  env: {
    ...process.env,
    // Skip opening .next/trace append WriteStream on filesystems (e.g. Google DriveFS) that reject O_APPEND writes with EINVAL.
    NEXT_TRACE_SPAN_THRESHOLD_MS: process.env.NEXT_TRACE_SPAN_THRESHOLD_MS ?? '999999999',
  },
});

if (result.error) {
  console.error(result.error);
  process.exit(1);
}

process.exit(result.status ?? 0);
