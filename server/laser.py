#!/usr/bin/env python3
"""Personal Markdown notebook. Run setup once, then serve behind Tailscale."""
import argparse
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import stat
import subprocess
import tempfile
import time
import uuid
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import RLock
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
DATA = Path(os.getenv('LASER_DATA', '~/Library/Application Support/LaserNotes')).expanduser().resolve()
COLORS = ('paper', 'sage', 'apricot', 'sky', 'lilac', 'rose', 'butter')
UID = r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}'
PHOTO = r'[0-9a-f]{64}'
MARK = '\n\n<!-- lasernotes '
LIMIT = 256 * 1024
MAX_PHOTO = 6 * 1024 * 1024
MAX_APK = 32 * 1024 * 1024
SESSIONS = {}
FAILURES = []
STORE_LOCK = RLock()


class Error(Exception):
    def __init__(self, status, message):
        self.status, self.message = status, message


def require(condition, status, message):
    if not condition:
        raise Error(status, message)


def atomic(path, data, expected=None):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        try:
            tmp.write(data)
            tmp.flush()
            os.fsync(tmp.fileno())
        except BaseException:
            os.unlink(tmp.name)
            raise
    try:
        if expected == '':
            # Publish a new note only if another writer has not claimed its path.
            try:
                os.link(tmp.name, path)
            except FileExistsError:
                raise Error(409, 'Note filename was created concurrently')
        else:
            if expected is not None:
                require(path.is_file() and not path.is_symlink()
                        and digest(path.read_bytes()) == expected, 409, 'Vault file changed during save')
            os.replace(tmp.name, path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def files():
    notes = {}
    for path in sorted(VAULT.glob('*.md')):
        if path.name.startswith('.') or not stat.S_ISREG(path.lstat().st_mode):
            continue
        require(path.stat().st_size <= LIMIT * 2, 422, 'Oversize Markdown file: ' + path.name)
        raw = path.read_bytes()
        content = raw.decode('utf-8').replace('\r\n', '\n')
        body, mark, tail = content.rpartition(MARK)
        meta = {}
        if mark and tail.rstrip().endswith(' -->'):
            try:
                meta = json.loads(tail.rstrip()[:-4])
                if not isinstance(meta, dict) or not re.fullmatch(UID, meta['id']):
                    raise ValueError('Invalid metadata')
            except (ValueError, TypeError, KeyError, AssertionError):
                raise Error(422, 'Invalid LaserNotes metadata in ' + path.name)
        else:
            body = content
        title = path.stem
        if body.startswith('# '):
            title, _, body = body[2:].partition('\n')
            body = body.removeprefix('\n')
        ident = meta.get('id', str(uuid.uuid5(uuid.NAMESPACE_URL, 'lasernotes/' + path.name)))
        require(ident not in notes, 409, 'Duplicate note ID in vault')
        note = dict(id=ident, title=title, body=body, color=meta.get('color', 'paper'),
                    state=meta.get('state', 'active'), pinned=meta.get('pinned', False),
                    rev=digest(raw), updated=int(path.stat().st_mtime * 1000))
        notes[ident] = (path, note)
    return notes


def save(obj):
    ident = obj.get('id')
    require(isinstance(ident, str) and re.fullmatch(UID, ident), 400, 'Invalid note ID')
    entry = files().get(ident)
    revision = entry[1]['rev'] if entry else ''
    require(revision == obj.get('rev'), 409, 'Another editor changed this note')
    title, body = obj.get('title'), obj.get('body')
    require(isinstance(title, str) and len(title) <= 512 and '\n' not in title and '\r' not in title
            and isinstance(body, str) and len(body.encode()) <= LIMIT, 400, 'Invalid title or note length')
    require(obj.get('color') in COLORS and obj.get('state') in ('active', 'archived', 'trash')
            and type(obj.get('pinned')) is bool, 400, 'Invalid note settings')
    meta = {k: obj[k] for k in ('id', 'color', 'state', 'pinned')}
    raw = ('# ' + title + '\n\n' + body + MARK + json.dumps(meta) + ' -->\n').encode()
    stem = re.sub(r'[^\w -]+', '', title).strip()[:50] or 'Note'
    path = entry[0] if entry else VAULT / (stem + ' ' + ident + '.md')
    require(not path.is_symlink() and (entry or not path.exists()), 409, 'Filename already in use')
    atomic(path, raw, expected=revision)
    return dict(meta, title=title, body=body, rev=digest(raw), updated=int(path.stat().st_mtime * 1000))


def mime(data):
    if data.startswith(b'\xff\xd8\xff'):
        return 'image/jpeg'
    if data.startswith(b'\x89PNG\r\n\x1a\n'):
        return 'image/png'
    if data[:4] == b'RIFF' and data[8:12] == b'WEBP':
        return 'image/webp'
    raise Error(415, 'Choose JPEG, PNG or WebP')


def cover_photo(folder):
    marker = folder / 'cover'
    if marker.exists():
        return marker.read_text() or None
    # Existing attachments have no marker. Use a stable cover until it is changed.
    return min((p.name for p in folder.glob('*') if re.fullmatch(PHOTO, p.name)), default=None)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def reply(self, status, data, kind='application/json', cookie=None, attachment=None):
        if kind == 'application/json':
            data = json.dumps(data).encode()
        self.send_response(status)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Content-Security-Policy', "default-src 'self'; img-src 'self' blob:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
        if attachment:
            self.send_header('Content-Disposition', f'attachment; filename="{attachment}"')
        if cookie:
            self.send_header('Set-Cookie', cookie)
        self.end_headers()
        self.wfile.write(data)

    def route(self, post):
        path = urlsplit(self.path).path
        assets = {
            '/': ('index.html', 'text/html; charset=utf-8'),
            '/app.js': ('app.js', 'text/javascript'),
            '/save.mjs': ('save.mjs', 'text/javascript'),
            '/style.css': ('style.css', 'text/css'),
        }
        if not post and path in assets:
            name, kind = assets[path]
            return self.reply(200, (ROOT / 'web' / name).read_bytes(), kind)
        auth = self.headers.get('Authorization', '')
        bearer = auth.startswith('Bearer ') and hmac.compare_digest(digest(auth[7:].encode()), TOKEN_HASH)
        jar = SimpleCookie()
        jar.load(self.headers.get('Cookie', ''))
        sid = jar['__Host-laser'].value if '__Host-laser' in jar else ''
        if post:
            require(self.headers.get('Content-Type', '').split(';')[0] == 'application/json', 415, 'Expected JSON')
            origin = self.headers.get('Origin')
            require(origin == ORIGIN if origin else bearer, 403, 'Untrusted request origin')
        if path == '/api/login' and post:
            now = time.monotonic()
            FAILURES[:] = [t for t in FAILURES if now - t < 60]
            require(len(FAILURES) < 10, 429, 'Try again in a minute')
            if not bearer:
                FAILURES.append(now)
                raise Error(401, 'Incorrect pairing key')
            for key in list(SESSIONS):
                if SESSIONS.get(key, 0) < now:
                    SESSIONS.pop(key, None)
            sid = secrets.token_urlsafe(32)
            SESSIONS[sid] = now + 7 * 86400
            return self.reply(200, {}, cookie='__Host-laser=' + sid + '; Path=/; Secure; HttpOnly; SameSite=Strict; Max-Age=604800')
        require(bearer or SESSIONS.get(sid, 0) > time.monotonic(), 401, 'Pair this device')
        if post and path == '/api/check-updates':
            require(self.headers.get('Origin') == ORIGIN, 403, 'Untrusted request origin')
            require(SESSIONS.get(sid, 0) > time.monotonic(), 401, 'Pair this browser')
            require(os.getenv('LASER_AUTO_DEPLOY') == '1', 503,
                    'Automatic deployment is disabled on the Mac mini')
            try:
                subprocess.run(['/bin/launchctl', 'kickstart',
                                f'gui/{os.getuid()}/dev.lasernotes.deploy'],
                               check=True, timeout=5, capture_output=True)
            except (OSError, subprocess.SubprocessError):
                raise Error(503, 'Could not start an update check on the Mac mini')
            return self.reply(202, {})
        if post and path == '/api/logout':
            SESSIONS.pop(sid, None)
            return self.reply(200, {}, cookie='__Host-laser=; Secure; HttpOnly; SameSite=Strict; Path=/; Max-Age=0')
        if not post and path == '/api/notes':
            with STORE_LOCK:
                notes = [dict(n, cover=cover_photo(DATA / 'photos' / n['id']))
                         for _, n in files().values()]
            return self.reply(200, notes)
        if not post and path == '/api/android/LaserNotes.apk':
            try:
                with (DATA / 'LaserNotes.apk').open('rb') as apk:
                    raw = apk.read(MAX_APK + 1)
            except FileNotFoundError:
                raise Error(404, 'No Android release is available yet')
            require(0 < len(raw) <= MAX_APK, 503, 'The Android release is unavailable')
            return self.reply(200, raw, 'application/vnd.android.package-archive',
                              attachment='LaserNotes.apk')
        match = re.fullmatch(r'/api/photos/(' + UID + r')(?:/(' + PHOTO + r'))?', path)
        if match:
            ident, photo = match.groups()
            require(ident in files(), 404, 'Note missing')
            folder = DATA / 'photos' / ident
            if not post:
                if not photo:
                    if urlsplit(self.path).query == "cover=1":
                        cover = cover_photo(folder)
                        return self.reply(200, [cover] if cover else [])
                    return self.reply(200, sorted(p.name for p in folder.glob('*') if re.fullmatch(PHOTO, p.name)))
                f = folder / photo
                require(f.is_file(), 404, 'Photo missing')
                raw = f.read_bytes()
                return self.reply(200, raw, mime(raw))
        require(post and (path == '/api/notes' or (match and not match.group(2))), 404, 'Unknown endpoint')
        length = int(self.headers.get('Content-Length', '0'))
        require(0 < length <= (MAX_PHOTO * 4 // 3 + 100 if match else LIMIT * 6 + 4096), 413, 'Request too large')
        obj = json.loads(self.rfile.read(length))
        require(isinstance(obj, dict), 400, 'Expected an object')
        if match:
            if obj.get('removeCover') is True:
                folder.mkdir(parents=True, exist_ok=True)
                atomic(folder / 'cover', b'')
                return self.reply(200, {})
            raw = base64.b64decode(obj['data'], validate=True)
            require(len(raw) <= MAX_PHOTO, 413, 'Photo exceeds 6 MiB')
            mime(raw)
            folder.mkdir(parents=True, exist_ok=True)
            atomic(folder / digest(raw), raw)
            atomic(folder / 'cover', digest(raw).encode())
            return self.reply(200, {'id': digest(raw)})
        with STORE_LOCK:
            note = save(obj)
        self.reply(200, note)

    def handle_request(self, post):
        try:
            self.route(post)
        except Error as e:
            self.reply(e.status, {'error': e.message})
        except (ValueError, KeyError, TypeError):
            self.reply(400, {'error': 'Invalid request or file contents'})
        except OSError:
            self.reply(503, {'error': 'Storage unavailable'})

    def do_GET(self):
        self.handle_request(False)

    def do_POST(self):
        self.handle_request(True)


class Server(ThreadingHTTPServer):
    def get_request(self):
        conn, address = super().get_request()
        conn.settimeout(10)
        return conn, address


if __name__ == '__main__':
    os.umask(0o077)
    p = argparse.ArgumentParser()
    p.add_argument('action', choices=['setup', 'serve', 'rotate-key'])
    p.add_argument('--vault', type=Path, help='Existing vault root')
    p.add_argument('--origin', help='Exact HTTPS origin seen by the browser')
    p.add_argument('--port', type=int, default=8731)
    a = p.parse_args()
    config = DATA / 'config.json'
    if a.action == 'setup':
        if config.exists() or not a.vault or not a.vault.is_dir() or not a.origin:
            p.error('Provide an existing vault and an HTTPS origin for first-time setup')
        origin = urlsplit(a.origin)
        if origin.scheme != 'https' or not origin.hostname or origin.username or origin.password or a.origin != 'https://' + origin.netloc:
            p.error('Use an HTTPS origin with no path or trailing slash')
        folder = a.vault.resolve() / 'LaserNotes'
        if folder.is_symlink():
            p.error('Choose a real vault folder')
        folder.mkdir(exist_ok=True)
        DATA.mkdir(parents=True, exist_ok=True)
        config_data = dict(vault=str(folder), origin=a.origin)
    else:
        config_data = json.loads(config.read_text())
    if a.action != 'serve':
        key = secrets.token_urlsafe(32)
        atomic(config, json.dumps(dict(config_data, key_hash=digest(key.encode()))).encode())
        print('Pairing key (store in your password manager):', key)
    else:
        VAULT, ORIGIN, TOKEN_HASH = Path(config_data['vault']), config_data['origin'], config_data['key_hash']
        if not VAULT.is_dir():
            p.error('Vault folder unavailable')
        Server(('127.0.0.1', a.port), Handler).serve_forever()
