#!/usr/bin/env node
'use strict';
const {spawnSync} = require('node:child_process');
const {isAbsolute} = require('node:path');
const configured = process.env.DEPLOYKIT_PYTHON;
if (configured && !isAbsolute(configured)) {
  console.error('DEPLOYKIT_PYTHON must be an absolute interpreter path.');
  process.exit(2);
}
const python = configured || (process.platform === 'win32' ? 'python.exe' : 'python3');
const run = (args, stdio) => spawnSync(python, ['-I', ...args], {stdio, shell:false});
const check = run(['-c', 'import deploykit.cli'], 'ignore');
if (check.status !== 0) {
  console.error('Install DeployKit from this checkout in Python 3.11+ and set DEPLOYKIT_PYTHON to that interpreter.');
  process.exit(127);
}
const result = run(['-m','deploykit',...process.argv.slice(2)], 'inherit');
process.exitCode = result.status ?? (result.signal === 'SIGINT' ? 130 : 1);
