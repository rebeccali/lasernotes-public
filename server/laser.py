#!/usr/bin/env python3
"""Personal Markdown notebook. Run setup once, then serve behind an HTTPS proxy."""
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

from accounts import AccountError, OWNER, accounts, change_account, configure, configured_origins, redeem_invite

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
USERS = {}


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


def files(user=OWNER):
    vault = Path(USERS[user]['vault'])
    require(vault.is_dir(), 503, 'Vault unavailable')
    prefix = 'lasernotes/' if user == OWNER else 'lasernotes/' + user + '/'
    notes = {}
    for path in sorted(vault.glob('*.md')):
        if path.name.startswith('.') or not stat.S_ISREG(path.lstat().st_mode):
            continue
        require(path.stat().st_size <= LIMIT * 2, 422, 'Oversize Markdown file')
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
                raise Error(422, 'Invalid LaserNotes metadata')
        else:
            body = content
        title = path.stem
        if body.startswith('# '):
            title, _, body = body[2:].partition('\n')
            body = body.removeprefix('\n')
        ident = meta.get('id') or str(uuid.uuid5(uuid.NAMESPACE_URL, prefix + path.name))
        require(ident not in notes, 409, 'Duplicate note ID in vault')
        note = dict(id=ident, title=title, body=body, color=meta.get('color', 'paper'),
                    state=meta.get('state', 'active'), pinned=meta.get('pinned', False),
                    rev=digest(raw), updated=int(path.stat().st_mtime * 1000))
        if not meta:
            note['_unmarked'] = True
        notes[ident] = (path, note)
    return notes


def save(obj, owner, entry):
    ident = obj['id']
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
    path = entry[0] if entry else Path(USERS[owner]['vault']) / (stem + ' ' + ident + '.md')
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


def user_data(user):
    return DATA if user == OWNER else DATA / 'users' / user


def sharing(user):
    path = user_data(user) / 'shares.json'
    return json.loads(path.read_text()) if path.exists() else {}


def set_collaborators(owner, ident, collaborators):
    grants = sharing(owner)
    if collaborators:
        grants[ident] = sorted(collaborators)
    else:
        grants.pop(ident, None)
    folder = user_data(owner)
    folder.mkdir(parents=True, exist_ok=True)
    atomic(folder / 'shares.json', json.dumps(grants).encode())


def visible(user):
    # Never use ownership or sharing fields supplied by a client or Markdown file.
    # Permissions live outside all synced vaults.
    result = {}
    for owner in USERS:
        grants = sharing(owner)
        if user != owner and not any(user in group for group in grants.values()):
            continue
        for ident, entry in files(owner).items():
            note = entry[1]
            # Plain Markdown can reuse a filename after deletion. Its derived
            # ID alone is never proof that this is the previously shared file.
            collaborators = [] if note.get('_unmarked') else grants.get(ident, [])
            if owner != user and (user not in collaborators or note['state'] != 'active'):
                continue
            require(ident not in result, 409, 'Duplicate note ID')
            result[ident] = (owner, entry, collaborators)
    return result


def describe(user, owner, note, collaborators):
    public = {k: v for k, v in note.items() if k != '_unmarked'}
    return dict(public, mine=user == owner, ownerName=USERS[owner]['name'],
                sharedWith=collaborators if user == owner else [],
                cover=cover_photo(user_data(owner) / 'photos' / note['id']))


def save_for(user, obj):
    ident = obj.get('id')
    require(isinstance(ident, str) and re.fullmatch(UID, ident), 400, 'Invalid note ID')
    found = visible(user).get(ident)
    if found:
        owner, entry, collaborators = found
        require(user == owner or obj.get('state') == 'active', 403, 'Only the owner can move this note')
    else:
        # A removed share or an offline save must never be turned into a new note.
        require(obj.get('rev') == '' and all(ident not in files(other) for other in USERS if other != user),
                404, 'Note unavailable')
        owner, entry, collaborators = user, None, []
    if (entry is None or entry[1].get('_unmarked')) and ident in sharing(owner):
        set_collaborators(owner, ident, [])
    note = save(obj, owner, entry)
    if note['state'] != 'active' and collaborators:
        set_collaborators(owner, ident, [])
        collaborators = []
    return describe(user, owner, note, collaborators)


def change_share(user, ident, obj):
    found = visible(user).get(ident)
    require(found, 404, 'Note unavailable')
    owner, entry, collaborators = found
    note = entry[1]
    require(user == owner, 403, 'Only the owner can share this note')
    other, enabled = obj.get('user'), obj.get('enabled')
    require(isinstance(other, str) and other in USERS and other != user and type(enabled) is bool,
            400, 'Choose another user')
    require(not enabled or note['state'] == 'active', 409, 'Restore the note first')
    updated = set(collaborators)
    if enabled:
        if note.get('_unmarked'):
            set_collaborators(owner, ident, [])
            note = save(note, owner, entry)
        updated.add(other)
    else:
        updated.discard(other)
    set_collaborators(owner, ident, updated)
    return describe(user, owner, note, sorted(updated))


def photo_request(user, ident, photo, cover_only, obj):
    found = visible(user).get(ident)
    require(found, 404, 'Note unavailable')
    owner = found[0]
    folder = user_data(owner) / 'photos' / ident
    if obj is None:
        cover = cover_photo(folder)
        if photo:
            require(owner == user or cover == photo, 404, 'Photo missing')
            f = folder / photo
            require(f.is_file() and not f.is_symlink(), 404, 'Photo missing')
            raw = f.read_bytes()
            return raw, mime(raw)
        if cover_only or owner != user:
            return ([cover] if cover else []), 'application/json'
        return sorted(p.name for p in folder.glob('*') if re.fullmatch(PHOTO, p.name)), 'application/json'
    if obj.get('removeCover') is True:
        folder.mkdir(parents=True, exist_ok=True)
        atomic(folder / 'cover', b'')
        return {}, 'application/json'
    raw = base64.b64decode(obj['data'], validate=True)
    require(len(raw) <= MAX_PHOTO, 413, 'Photo exceeds 6 MiB')
    mime(raw)
    folder.mkdir(parents=True, exist_ok=True)
    hash_id = digest(raw)
    atomic(folder / hash_id, raw)
    atomic(folder / 'cover', hash_id.encode())
    return {'id': hash_id}, 'application/json'


def directory(user):
    return dict(me=user, users=[dict(id=uid, name=item['name']) for uid, item in USERS.items()])


def apply_accounts(config):
    global USERS
    updated = accounts(config)
    for sid, (account, _) in list(SESSIONS.items()):
        if account not in updated or updated[account]['key_hash'] != USERS[account]['key_hash']:
            SESSIONS.pop(sid, None)
    USERS = updated


def response_origin(config, origin):
    origins = config['origins'] if 'origins' in config else [config['origin']]
    return origin if origin in origins else origins[0]


def failed_login(message):
    now = time.monotonic()
    FAILURES[:] = [t for t in FAILURES if now - t < 60]
    require(len(FAILURES) < 10, 429, 'Try again in a minute')
    FAILURES.append(now)
    raise Error(401, message)


def new_session(user):
    now = time.monotonic()
    for sid, (_, expiry) in list(SESSIONS.items()):
        if expiry < now:
            SESSIONS.pop(sid, None)
    sid = secrets.token_urlsafe(32)
    expiry = now + 7 * 86400
    SESSIONS[sid] = (user, expiry)
    return user, sid, expiry


def session_cookie(sid):
    return '__Host-laser=' + sid + '; Path=/; Secure; HttpOnly; SameSite=Strict; Max-Age=604800'


def manage_account(obj, origin):
    action, uid, name = obj.get('action'), obj.get('user'), obj.get('name')
    require(action in ('add-user', 'set-name', 'rotate-key', 'create-invite') and isinstance(uid, str),
            400, 'Invalid account request')
    fields = {'action', 'user'}
    if action in ('add-user', 'set-name'):
        fields.add('name')
        require(isinstance(name, str), 400, 'Provide a display name')
    require(set(obj) == fields, 400, 'Unexpected account fields')
    try:
        config, key = change_account(DATA, atomic, action, uid, name, owner_hash=USERS[OWNER]['key_hash'])
    except AccountError as error:
        raise Error(400, str(error)) from error
    apply_accounts(config)
    result = directory(OWNER)
    if action == 'create-invite':
        result.update(invite=key, origin=response_origin(config, origin))
    elif key:
        result['key'] = key
    return result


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

    def read_object(self, limit):
        length = int(self.headers.get('Content-Length', '0'))
        require(0 < length <= limit, 413, 'Request too large')
        obj = json.loads(self.rfile.read(length))
        require(isinstance(obj, dict), 400, 'Expected an object')
        return obj

    def authenticate(self, path, post):
        auth = self.headers.get('Authorization', '')
        bearer = None
        if auth.startswith('Bearer '):
            token = digest(auth[7:].encode())
            bearer = next((user for user, item in USERS.items()
                           if any(hmac.compare_digest(token, hashed)
                                  for hashed in [item['key_hash'], *item.get('device_hashes', [])])), None)
        jar = SimpleCookie()
        jar.load(self.headers.get('Cookie', ''))
        sid = jar['__Host-laser'].value if '__Host-laser' in jar else ''
        if post:
            require(self.headers.get('Content-Type', '').split(';')[0] == 'application/json', 415, 'Expected JSON')
            origin = self.headers.get('Origin')
            # Native clients omit Origin. Let revoked bearer keys reach the
            # 401 check below so those devices can prompt for a new key.
            if origin is not None or not auth.startswith('Bearer '):
                require(origin in ORIGINS, 403, 'Untrusted request origin')
        if path == '/api/login' and post:
            if not bearer:
                failed_login('Incorrect pairing key')
            return new_session(bearer)
        session, expiry = SESSIONS.get(sid, (None, 0))
        user = bearer if auth else (session if expiry > time.monotonic() else None)
        require(user in USERS, 401, 'Pair this device')
        require(self.headers.get('X-Laser-User', user) == user, 401, 'Account changed')
        return user, sid, expiry

    def redeem(self):
        origin = self.headers.get('Origin')
        require(origin is None or origin in ORIGINS, 403, 'Untrusted request origin')
        require(self.headers.get('Content-Type', '').split(';')[0] == 'application/json', 415, 'Expected JSON')
        obj = self.read_object(4096)
        token, session = obj.get('invite'), obj.get('session', True)
        require(set(obj) <= {'invite', 'session'} and isinstance(token, str) and type(session) is bool,
                400, 'Expected an invite and optional boolean session')
        with STORE_LOCK:
            redeemed = (redeem_invite(DATA, atomic, token)
                        if re.fullmatch(r'[A-Za-z0-9_-]{43}', token) else None)
            # The shared failure window never blocks a valid invite.
            if redeemed is None:
                failed_login('This invite link has expired or was already used. Ask for a new one.')
            config, user, key = redeemed
            apply_accounts(config)
            cookie = session_cookie(new_session(user)[1]) if origin is not None and session else None
        return self.reply(200, dict(key=key, user=user, origin=response_origin(config, origin)), cookie=cookie)

    def route(self, post):
        path = urlsplit(self.path).path
        assets = {
            '/': ('index.html', 'text/html; charset=utf-8'),
            '/pair': ('pair.html', 'text/html; charset=utf-8'),
            '/pair.js': ('pair.js', 'text/javascript'),
            '/qrcode.js': ('qrcode.js', 'text/javascript'),
            '/app.js': ('app.js', 'text/javascript'),
            '/save.mjs': ('save.mjs', 'text/javascript'),
            '/style.css': ('style.css', 'text/css'),
        }
        if not post and path in assets:
            name, kind = assets[path]
            return self.reply(200, (ROOT / 'web' / name).read_bytes(), kind)
        if post and path == '/api/redeem':
            return self.redeem()
        with STORE_LOCK:
            user, sid, expiry = self.authenticate(path, post)
        if path == '/api/login' and post:
            return self.reply(200, {}, cookie=session_cookie(sid))
        if not post and path == '/api/users':
            return self.reply(200, directory(user))
        if path in ('/users', '/users.js') or (post and path == '/api/users'):
            require(user == OWNER, 403, 'Only the server owner can manage users')
            require(not self.headers.get('Authorization'), 403, 'Use the paired browser')
            if not post:
                asset, kind = ('users.html', 'text/html; charset=utf-8') if path == '/users' else ('users.js', 'text/javascript')
                return self.reply(200, (ROOT / 'web' / asset).read_bytes(), kind)
            require(path == '/api/users', 404, 'Unknown endpoint')
            require(self.headers.get('Origin') in ORIGINS, 403, 'Untrusted request origin')
            obj = self.read_object(4096)
            with STORE_LOCK:
                # Another request may have rotated the key while the body arrived.
                require(SESSIONS.get(sid) == (OWNER, expiry) and expiry > time.monotonic(), 401, 'Pair this browser')
                result = manage_account(obj, self.headers.get('Origin'))
            return self.reply(200, result)
        if post and path == '/api/check-updates':
            require(self.headers.get('Origin') in ORIGINS, 403, 'Untrusted request origin')
            require(SESSIONS.get(sid) == (user, expiry) and expiry > time.monotonic(), 401, 'Pair this browser')
            require(user == OWNER, 403, 'Only the server owner can deploy updates')
            require(os.getenv('LASER_AUTO_DEPLOY') == '1', 503,
                    'Automatic deployment is disabled on the server')
            try:
                subprocess.run(['/bin/launchctl', 'kickstart',
                                f'gui/{os.getuid()}/dev.lasernotes.deploy'],
                               check=True, timeout=5, capture_output=True)
            except (OSError, subprocess.SubprocessError):
                raise Error(503, 'Could not start an update check on the server')
            return self.reply(202, {})
        if post and path == '/api/logout':
            with STORE_LOCK:
                SESSIONS.pop(sid, None)
            return self.reply(200, {}, cookie='__Host-laser=; Secure; HttpOnly; SameSite=Strict; Path=/; Max-Age=0')
        if not post and path == '/api/notes':
            with STORE_LOCK:
                notes = [describe(user, owner, note, collaborators)
                         for owner, (_, note), collaborators in visible(user).values()]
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
        share = re.fullmatch(r'/api/shares/(' + UID + r')', path)
        obj = None
        if post:
            require(path == '/api/notes' or share or (match and not match.group(2)), 404, 'Unknown endpoint')
            obj = self.read_object(MAX_PHOTO * 4 // 3 + 100 if match else LIMIT * 6 + 4096)
        # A slow upload can outlive its pairing key or a sharing grant.
        # Recheck access under the same lock as the actual operation.
        with STORE_LOCK:
            self.authenticate(path, post)
            kind = 'application/json'
            if match:
                result, kind = photo_request(user, *match.groups(), urlsplit(self.path).query == 'cover=1', obj)
            elif post and share:
                result = change_share(user, share.group(1), obj)
            elif post:
                result = save_for(user, obj)
            else:
                raise Error(404, 'Unknown endpoint')
        self.reply(200, result, kind)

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
    p.add_argument('action', choices=['setup', 'serve', 'add-user', 'set-name', 'rotate-key', 'add-origin', 'remove-origin'])
    p.add_argument('address', nargs='?', help='Canonical HTTPS origin to add or remove')
    p.add_argument('--vault', type=Path, help='Existing vault root')
    p.add_argument('--origin', help='Exact HTTPS origin seen by the browser')
    p.add_argument('--port', type=int, default=8731)
    p.add_argument('--user', default=OWNER, help='Account ID (defaults to owner)')
    p.add_argument('--name', help='Display name shown to other users')
    a = p.parse_args()
    if a.address is not None and a.action not in ('add-origin', 'remove-origin'):
        p.error('An address argument is only used with add-origin and remove-origin')
    config = configure(p, a, DATA, atomic)
    if a.action == 'serve':
        USERS = accounts(config)
        ORIGINS = configured_origins(config)
        if not all(Path(item['vault']).is_dir() for item in USERS.values()):
            p.error('Vault folder unavailable')
        Server(('127.0.0.1', a.port), Handler).serve_forever()
