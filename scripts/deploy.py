#!/usr/bin/env python3
"""Update a dedicated Mac mini checkout from GitHub's main branch."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from urllib.error import URLError
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
SERVER = f'gui/{os.getuid()}/dev.lasernotes.server'
ORIGIN = 'http://127.0.0.1:8731'


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT).decode().strip()


def test_revision(revision):
    with tempfile.TemporaryDirectory(prefix='lasernotes-deploy-') as folder:
        archive = Path(folder) / 'source.tar'
        git('archive', '-o', str(archive), revision)
        subprocess.run(['tar', '-xf', str(archive), '-C', folder], check=True)
        subprocess.run([sys.executable, '-m', 'unittest', 'discover', '-s', 'tests', '-q'],
                       cwd=folder, check=True)


def restart():
    subprocess.run(['launchctl', 'kickstart', '-k', SERVER], check=True)
    expected = (ROOT / 'web/index.html').read_bytes()
    for _ in range(20):
        try:
            with urlopen(ORIGIN + '/', timeout=2) as response:
                if response.read(len(expected) + 1) == expected:
                    return
        except (URLError, TimeoutError):
            pass
        time.sleep(0.5)
    raise RuntimeError('The local LaserNotes server failed its health check')


def deploy():
    if git('branch', '--show-current') != 'main' or git('status', '--porcelain'):
        raise RuntimeError('Use a clean deployment checkout on main')
    previous = git('rev-parse', 'HEAD')
    git('fetch', '--no-tags', 'origin', 'refs/heads/main')
    target = git('rev-parse', 'FETCH_HEAD')
    if previous == target:
        return
    git('merge-base', '--is-ancestor', previous, target)
    test_revision(target)
    git('merge', '--ff-only', target)
    try:
        restart()
    except Exception:
        git('reset', '--keep', previous)
        restart()
        raise
    print(f'Deployed {target}', flush=True)


if __name__ == '__main__':
    try:
        deploy()
    except (OSError, RuntimeError, subprocess.CalledProcessError) as error:
        sys.exit(f'Deployment failed: {error}')
