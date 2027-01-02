#!/usr/bin/env python3
"""Update a dedicated Mac mini checkout from GitHub's main branch."""
from email.utils import parsedate_to_datetime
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
from urllib.error import HTTPError, URLError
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
RELEASE_INTERVAL = 15 * 60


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


def download(url, limit, etag=None):
    headers = {'User-Agent': 'LaserNotes-deploy'}
    if etag:
        headers['If-None-Match'] = etag
    request = Request(url, headers=headers)
    with urlopen(request, timeout=10) as response:
        data = response.read(limit + 1)
        response_etag = response.headers.get('ETag') if url == LATEST_RELEASE else None
    if not data or len(data) > limit:
        raise ValueError('Empty or oversized release download')
    return data, response_etag


def verify_signer(apk, verifier, fingerprint):
    result = subprocess.run(['/usr/bin/java', '-jar', str(verifier), 'verify', '--print-certs', str(apk)],
                            capture_output=True, text=True, timeout=30)
    if result.returncode:
        raise ValueError('apksigner could not verify the APK (check the verifier JAR and Java)')
    signers = re.findall(r'^Signer #\d+ certificate SHA-256 digest: ([0-9a-fA-F]{64})$',
                         result.stdout, re.MULTILINE)
    if [signer.lower() for signer in signers] != [fingerprint]:
        raise ValueError('APK signing certificate does not match the configured fingerprint')


def update_apk(data, etag=None):
    pin = data / 'android-signing.sha256'
    try:
        fingerprint = pin.read_text(encoding='ascii').strip().lower()
    except FileNotFoundError:
        return
    if not re.fullmatch(r'[0-9a-f]{64}', fingerprint):
        raise ValueError('Invalid Android signing certificate fingerprint')

    try:
        metadata, release_etag = download(LATEST_RELEASE, 1024 * 1024, etag)
    except HTTPError as error:
        if error.code == 304 and etag:
            error.close()
            return etag
        raise
    release = json.loads(metadata)
    tag = release['tag_name']
    urls = {}
    for name in (APK, APK + '.sha256'):
        matches = [asset['browser_download_url'] for asset in release['assets'] if asset['name'] == name]
        if (len(matches) != 1 or not isinstance(matches[0], str)
                or not matches[0].startswith(RELEASE_DOWNLOADS)):
            raise ValueError(f'Latest GitHub release is missing a download for {name}')
        urls[name] = matches[0]
    checksum, _ = download(urls[APK + '.sha256'], 512)
    checksum = checksum.decode('ascii').strip()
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
        return release_etag

    raw, _ = download(urls[APK], MAX_APK)
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError('APK SHA-256 checksum mismatch')
    with tempfile.TemporaryDirectory(prefix='apk-', dir=data) as folder:
        candidate = Path(folder) / APK
        candidate.write_bytes(raw)
        verify_signer(candidate, data / 'apksigner.jar', fingerprint)
        candidate.replace(destination)
    print(f'Installed Android APK from GitHub release {tag}', flush=True)
    return release_etag


def retry_at(headers, now):
    deadlines = []
    try:
        deadlines.append(int(headers.get('X-RateLimit-Reset', '')))
    except ValueError:
        pass
    retry_after = headers.get('Retry-After', '')
    try:
        deadlines.append(now + int(retry_after))
    except ValueError:
        try:
            deadlines.append(parsedate_to_datetime(retry_after).timestamp())
        except (TypeError, ValueError, OverflowError):
            pass
    future = [deadline for deadline in deadlines if deadline > now]
    return max(future, default=now + RELEASE_INTERVAL)


def apk_identity():
    try:
        stat = (DATA / APK).stat()
    except FileNotFoundError:
        return None
    return [stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns]


def check_release(force):
    if not (DATA / 'android-signing.sha256').exists():
        return
    path = DATA / 'android-release.json'
    try:
        state = json.loads(path.read_text(encoding='utf-8'))
    except (FileNotFoundError, ValueError):
        state = {}
    if not isinstance(state, dict):
        state = {}
    now = time.time()
    if now < state.get('retry_at', 0):
        return
    if not force and now < state.get('last_check', -RELEASE_INTERVAL) + RELEASE_INTERVAL:
        return

    failure = None
    state.pop('retry_at', None)
    state['last_check'] = now
    try:
        # A missing or manually replaced APK needs a fresh release check.
        etag = state.get('etag') if state.get('apk_identity') == apk_identity() else None
        state['etag'] = update_apk(DATA, etag)
        state['apk_identity'] = apk_identity()
    except HTTPError as error:
        with error:
            if error.code in (403, 429):
                headers = error.headers if error.headers is not None else {}
                state['retry_at'] = retry_at(headers, time.time())
                failure = f'GitHub release request was rate limited (HTTP {error.code})'
            else:
                failure = str(error)
    except (OSError, ValueError, KeyError, TypeError, HTTPException, subprocess.SubprocessError) as error:
        failure = str(error)
    previous_failure = state.get('failure')
    state['failure'] = failure
    with tempfile.TemporaryDirectory(prefix='release-', dir=DATA) as folder:
        candidate = Path(folder) / path.name
        candidate.write_text(json.dumps(state) + '\n', encoding='utf-8')
        candidate.replace(path)
    if failure and failure != previous_failure:
        print(f'Android APK update failed: {failure}', file=sys.stderr, flush=True)
    elif previous_failure and failure is None:
        print('Android APK update recovered', flush=True)


def refresh_apk(force=False):
    try:
        check_release(force)
    except (OSError, TypeError) as error:
        print(f'Android APK update failed: {error}', file=sys.stderr, flush=True)


def deploy():
    if git('branch', '--show-current') != 'main' or git('status', '--porcelain'):
        raise RuntimeError('Use a clean deployment checkout on main')
    previous = git('rev-parse', 'HEAD')
    git('fetch', '--no-tags', 'origin', 'refs/heads/main')
    target = git('rev-parse', 'FETCH_HEAD')
    if previous == target:
        return False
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
    return True


def main():
    refresh_apk(force=deploy())


if __name__ == '__main__':
    try:
        main()
    except (OSError, RuntimeError, subprocess.CalledProcessError) as error:
        sys.exit(f'Deployment failed: {error}')
