#!/usr/bin/env python3
"""Update a dedicated Mac mini checkout from GitHub's main branch."""
import hashlib
from http.client import HTTPException
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
from urllib.error import URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
SERVER = f'gui/{os.getuid()}/dev.lasernotes.server'
ORIGIN = 'http://127.0.0.1:8731'
DATA = Path(os.getenv('LASER_DATA', '~/Library/Application Support/LaserNotes')).expanduser()
REPOSITORY = 'rebeccali/lasernotes-public'
LATEST_RELEASE = f'https://api.github.com/repos/{REPOSITORY}/releases/latest'
RELEASE_DOWNLOADS = f'https://github.com/{REPOSITORY}/releases/download/'
APK = 'LaserNotes.apk'
MAX_APK = 32 * 1024 * 1024  # Match the web server's download limit.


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


def download(url, limit):
    request = Request(url, headers={'User-Agent': 'LaserNotes-deploy'})
    with urlopen(request, timeout=10) as response:
        data = response.read(limit + 1)
    if not data or len(data) > limit:
        raise ValueError('Empty or oversized release download')
    return data


def verify_signer(apk, verifier, fingerprint):
    result = subprocess.run(['/usr/bin/java', '-jar', str(verifier), 'verify', '--print-certs', str(apk)],
                            capture_output=True, text=True, timeout=30)
    if result.returncode:
        raise ValueError('apksigner could not verify the APK (check the verifier JAR and Java)')
    signers = re.findall(r'^Signer #\d+ certificate SHA-256 digest: ([0-9a-fA-F]{64})$',
                         result.stdout, re.MULTILINE)
    if [signer.lower() for signer in signers] != [fingerprint]:
        raise ValueError('APK signing certificate does not match the configured fingerprint')


def update_apk(data):
    pin = data / 'android-signing.sha256'
    try:
        fingerprint = pin.read_text(encoding='ascii').strip().lower()
    except FileNotFoundError:
        return
    if not re.fullmatch(r'[0-9a-f]{64}', fingerprint):
        raise ValueError('Invalid Android signing certificate fingerprint')

    release = json.loads(download(LATEST_RELEASE, 1024 * 1024))
    tag = release['tag_name']
    urls = {}
    for name in (APK, APK + '.sha256'):
        matches = [asset['browser_download_url'] for asset in release['assets'] if asset['name'] == name]
        if (len(matches) != 1 or not isinstance(matches[0], str)
                or not matches[0].startswith(RELEASE_DOWNLOADS)):
            raise ValueError(f'Latest GitHub release is missing a download for {name}')
        urls[name] = matches[0]
    checksum = download(urls[APK + '.sha256'], 512).decode('ascii').strip()
    match = re.fullmatch(r'([0-9a-fA-F]{64}) [ *]LaserNotes\.apk', checksum)
    if not match:
        raise ValueError('Invalid APK checksum file')
    expected = match[1].lower()

    destination = data / APK
    try:
        with destination.open('rb') as existing:
            current = existing.read(MAX_APK + 1)
    except FileNotFoundError:
        current = b''
    if 0 < len(current) <= MAX_APK and hashlib.sha256(current).hexdigest() == expected:
        return

    raw = download(urls[APK], MAX_APK)
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError('APK SHA-256 checksum mismatch')
    with tempfile.TemporaryDirectory(prefix='apk-', dir=data) as folder:
        candidate = Path(folder) / APK
        candidate.write_bytes(raw)
        verify_signer(candidate, data / 'apksigner.jar', fingerprint)
        candidate.replace(destination)
    print(f'Installed Android APK from GitHub release {tag}', flush=True)


def refresh_apk():
    try:
        update_apk(DATA)
    except (OSError, ValueError, KeyError, TypeError, HTTPException, subprocess.SubprocessError) as error:
        print(f'Android APK update failed: {error}', file=sys.stderr, flush=True)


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
        refresh_apk()
    except (OSError, RuntimeError, subprocess.CalledProcessError) as error:
        sys.exit(f'Deployment failed: {error}')
