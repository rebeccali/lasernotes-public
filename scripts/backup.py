#!/usr/bin/env python3
"""Snapshot top-level note files into a separate, single-writer Git repository."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'server'))
from laser import DATA, atomic


def backup(remote=None):
    vault = Path(json.loads((DATA / 'config.json').read_text())['vault'])
    if not vault.is_dir():
        raise SystemExit('Vault is unavailable')
    repo = DATA / 'markdown-backup'
    repo.mkdir(exist_ok=True)

    def git(*args, check=True, quiet=False):
        return subprocess.run(['git', '-C', str(repo), *args], check=check,
                              capture_output=quiet, env={**os.environ, 'GIT_TERMINAL_PROMPT': '0'}, timeout=120)

    with (DATA / 'backup.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not (repo / '.git').is_dir():
            git('init', '-b', 'main')
            git('config', 'user.name', 'LaserNotes')
            git('config', 'user.email', 'lasernotes@localhost')
        if remote:
            if not re.fullmatch(r'git@github\.com:[\w.-]+/[\w.-]+\.git', remote):
                raise SystemExit('Use the SSH URL of your private GitHub repository')
            git('remote', 'add', 'origin', remote)
        snapshot = {p.name: p.read_bytes() for p in vault.glob('*.md')
                    if not p.name.startswith('.') and stat.S_ISREG(p.lstat().st_mode)}
        folder = repo / 'notes'
        folder.mkdir(exist_ok=True)
        for name, data in snapshot.items():
            dest = folder / name
            if not dest.exists() or dest.read_bytes() != data:
                atomic(dest, data)
        for p in folder.glob('*.md'):
            if p.name not in snapshot:
                p.unlink()
        if snapshot or git('ls-files', '--', 'notes', quiet=True).stdout:
            git('add', '-A', '--', 'notes')
        diff = git('diff', '--cached', '--quiet', check=False).returncode
        if diff == 1:
            git('commit', '-m', 'Update notebook')
        elif diff:
            raise SystemExit(diff)
        has_commit = git('rev-parse', '--verify', '--quiet', 'HEAD', check=False, quiet=True).returncode == 0
        if has_commit and git('remote', 'get-url', 'origin', check=False, quiet=True).returncode == 0:
            git('push', 'origin', 'HEAD:main')


if __name__ == '__main__':
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument('--github', help='Configure origin on first run')
    backup(parser.parse_args().github)
