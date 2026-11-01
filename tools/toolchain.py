"""Find the SH-2 tools without depending on a Kangaroo checkout."""
import os
from pathlib import Path
import shutil


def tool(name):
    prefix = os.environ.get('CROSS_COMPILE')
    if not prefix:
        local = Path(__file__).resolve().parents[1] / 'toolchain/sh-elf/bin/sh-elf-'
        prefix = str(local) if Path(str(local) + 'gcc').is_file() else 'sh-elf-'
    command = prefix + name
    found = shutil.which(command)
    if not found:
        raise FileNotFoundError(
            f'{command} not found; build toolchain/build.sh, add sh-elf tools to PATH, '
            'or set CROSS_COMPILE=/path/to/bin/sh-elf-')
    return Path(found).resolve()
