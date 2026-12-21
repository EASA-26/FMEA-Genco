import { execFileSync } from 'node:child_process';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const repoRoot = fileURLToPath(new URL('../../../../', import.meta.url));

export default function globalSetup() {
  const python = process.env.FMEA_PYTHON || 'python';
  execFileSync(
    python,
    [
      'tools/pages/parity/native_outputs.py',
      '--out', path.join(process.env.FMEA_E2E_LOG_DIR, 'native'),
      '--only', 'sample,edge,large',
    ],
    { cwd: repoRoot, stdio: 'inherit' },
  );
}
