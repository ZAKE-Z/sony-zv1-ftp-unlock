"""Rebuild the FTP edit and Wi-Fi menu writers with ARM EABI GCC."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def header(patches):
    rows = []
    for patch in patches:
        old, new = (bytes.fromhex(patch[key]) for key in ('old', 'new'))
        if not 0 < len(old) == len(new) <= 512:
            raise ValueError('Invalid patch length')
        offset = int(patch['offset'], 16)
        arrays = ['(const unsigned char[]){' + ','.join(map(str, b)) + '}' for b in (old, new)]
        rows.append(f'{{{offset},{len(old)},{arrays[0]},{arrays[1]}}}')
    return 'static const struct Patch plan[] = {\n' + ',\n'.join(rows) + '\n};\n'


def main():
    path = ROOT / 'resources/catalog.json'
    catalog = json.loads(path.read_text(encoding='utf8'))
    with TemporaryDirectory() as tmp:
        # New toolchains otherwise select GLIBC_2.34, absent on ZV-1.
        start = Path(tmp) / 'start.S'
        start.write_text('.symver __libc_start_main,__libc_start_main@GLIBC_2.4\n'
                         + (HERE / 'start.S').read_text())
        for row in catalog['variants'] + catalog['stable_rollback']:
            if not row['writer'].startswith('tv_') and row['target'] != '/usr/lib/libObj.so':
                continue
            (Path(tmp) / 'plan.h').write_text(header(row['patches']))
            output = ROOT / 'assets' / row['writer']
            subprocess.run([os.getenv('CC', 'arm-linux-gnueabi-gcc'), '-Os', '-marm',
                            '-nostdlib', '-no-pie', '-fno-builtin', '-fno-stack-protector',
                            '-Wl,--build-id=none,-z,max-page-size=4096,--no-dynamic-linker',
                            '-s', '-I', tmp, '-DPATCH_PLAN="plan.h"',
                            start, HERE / 'menu_writer.c', '-l:libc.so.6',
                            '-Wl,--as-needed', '-l:ld-linux.so.3', '-o', output], check=True)
            row['writer_sha256'] = hashlib.sha256(output.read_bytes()).hexdigest()
    path.write_bytes((json.dumps(catalog, indent=2, ensure_ascii=False) + '\n').encode())


if __name__ == '__main__':
    main()
