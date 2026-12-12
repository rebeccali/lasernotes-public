import base64
import concurrent.futures
import http.client
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'server'))
import laser


class Notebook(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        laser.DATA = root / 'data'
        laser.DATA.mkdir()
        laser.VAULT = root / 'vault'
        laser.VAULT.mkdir()
        self.token = uuid.uuid4().hex
        laser.TOKEN_HASH = laser.digest(self.token.encode())
        laser.ORIGIN = 'https://mini.test'
        self.s = laser.Server(('127.0.0.1', 0), laser.Handler)
        threading.Thread(target=self.s.serve_forever, daemon=True).start()
        self.addCleanup(self.s.server_close)
        self.addCleanup(self.s.shutdown)
        self.note = dict(id=str(uuid.uuid4()), rev='', title='Shopping', body='- [ ] 1 cup oil',
                         pinned=True, color='sage', state='active')

    def request(self, path, obj=None, auth=True, headers=None):
        h = {'Content-Type': 'application/json'}
        if auth:
            h['Authorization'] = 'Bearer ' + self.token
        h.update(headers or {})
        conn = http.client.HTTPConnection('127.0.0.1', self.s.server_port)
        conn.request('GET' if obj is None else 'POST', path, None if obj is None else json.dumps(obj), h)
        r = conn.getresponse()
        data = r.read()
        if r.getheader('Content-Type') == 'application/json':
            data = json.loads(data)
        result = r.status, data, r.getheader('Set-Cookie')
        conn.close()
        return result

    def test_browser_save_module_is_served(self):
        status, script, _ = self.request('/save.mjs', auth=False)
        self.assertEqual(200, status)
        self.assertEqual((ROOT / 'web/save.mjs').read_bytes(), script)

    def test_browser_pairing_and_csrf(self):
        self.assertEqual(401, self.request('/api/notes', auth=False)[0])
        code, _, cookie = self.request('/api/login', {}, headers={'Origin': laser.ORIGIN})
        self.assertEqual(200, code)
        for flag in ('HttpOnly', 'SameSite=Strict', 'Secure'):
            self.assertIn(flag, cookie)
        h = {'Cookie': cookie.split(';')[0], 'Origin': 'https://other.test'}
        self.assertEqual(403, self.request('/api/notes', self.note, False, h)[0])
        h['Origin'] = laser.ORIGIN
        self.assertEqual(200, self.request('/api/notes', self.note, False, h)[0])
        self.assertEqual(200, self.request('/api/logout', {}, False, h)[0])
        self.assertEqual(401, self.request('/api/notes', auth=False, headers=h)[0])

    def test_update_check_requires_paired_browser_and_starts_deploy_agent(self):
        path = '/api/check-updates'
        origin = {'Origin': laser.ORIGIN}
        code, _, cookie = self.request('/api/login', {}, headers=origin)
        self.assertEqual(200, code)
        session = {**origin, 'Cookie': cookie.split(';')[0]}
        with patch.dict(os.environ, LASER_AUTO_DEPLOY='0'), patch('laser.subprocess.run') as launch:
            self.assertEqual(401, self.request(path, {}, headers=origin)[0])
            self.assertEqual(403, self.request(path, {}, False,
                             {**session, 'Origin': 'https://other.test'})[0])
            self.assertEqual(503, self.request(path, {}, False, session)[0])
            launch.assert_not_called()
        with patch.dict(os.environ, LASER_AUTO_DEPLOY='1'), patch('laser.subprocess.run') as launch:
            self.assertEqual(202, self.request(path, {}, False, session)[0])
            launch.assert_called_once_with(
                ['/bin/launchctl', 'kickstart', f'gui/{os.getuid()}/dev.lasernotes.deploy'],
                check=True, timeout=5, capture_output=True)
            launch.side_effect = subprocess.TimeoutExpired('launchctl', 5)
            self.assertEqual(503, self.request(path, {}, False, session)[0])

    def test_android_apk_requires_pairing(self):
        path = '/api/android/LaserNotes.apk'
        self.assertEqual(401, self.request(path, auth=False)[0])
        self.assertEqual(404, self.request(path)[0])
        apk = b'fixture APK bytes'
        (laser.DATA / 'LaserNotes.apk').write_bytes(apk)
        self.assertEqual((200, apk, None), self.request(path))
        self.assertEqual(401, self.request(path, auth=False)[0])
        _, _, cookie = self.request('/api/login', {}, headers={'Origin': laser.ORIGIN})
        self.assertEqual((200, apk, None), self.request(path, auth=False,
                         headers={'Cookie': cookie.split(';')[0]}))
        conn = http.client.HTTPConnection('127.0.0.1', self.s.server_port)
        self.addCleanup(conn.close)
        conn.request('GET', path, headers={'Authorization': 'Bearer ' + self.token})
        response = conn.getresponse()
        self.assertEqual('application/vnd.android.package-archive', response.getheader('Content-Type'))
        self.assertEqual('attachment; filename="LaserNotes.apk"', response.getheader('Content-Disposition'))
        response.read()

    def test_obsidian_rename_conflict_and_trash(self):
        _, old, _ = self.request('/api/notes', self.note)
        f, = laser.VAULT.glob('*.md')
        renamed = f.rename(f.with_name('Pantry.md'))
        renamed.write_text(renamed.read_text().replace('1 cup', '2 cups'))
        current, = self.request('/api/notes')[1]
        self.assertEqual(current['id'], old['id'])
        self.assertIn('2 cups', current['body'])
        self.assertEqual(409, self.request('/api/notes', old)[0])
        for state in ('archived', 'trash', 'active'):
            code, current, _ = self.request('/api/notes', dict(current, state=state))
            self.assertEqual(200, code)
            self.assertIn('2 cups', renamed.read_text())
        for color in ('paper', 'sage', 'apricot', 'sky', 'lilac', 'rose', 'butter'):
            code, current, _ = self.request('/api/notes', dict(current, color=color))
            self.assertEqual(200, code)
            self.assertEqual(color, current['color'])
        self.assertEqual(400, self.request('/api/notes', dict(current, color='invalid'))[0])

    def test_parallel_revision(self):
        old = self.request('/api/notes', self.note)[1]
        def update(i):
            return self.request('/api/notes', dict(old, body=str(i)))[0]
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            self.assertEqual([200, 409], sorted(pool.map(update, range(2))))

    def test_photos_and_filesystem_boundary(self):
        self.request('/api/notes', self.note)
        path = '/api/photos/' + self.note['id']
        png = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aF6kAAAAASUVORK5CYII=')
        key = self.request(path, {'data': base64.b64encode(png).decode()})[1]['id']
        self.assertEqual(self.request(path)[1], [key])
        self.assertEqual(self.request(path + '/' + key)[1], png)
        self.assertEqual(401, self.request(path + '/' + key, auth=False)[0])
        self.assertEqual(415, self.request(path, {'data': 'PHN2Zz4='})[0])
        self.assertEqual(len(list(laser.VAULT.iterdir())), 1)
        (laser.VAULT / 'alias.md').symlink_to(Path(__file__))
        self.assertEqual(len(self.request('/api/notes')[1]), 1)
        self.assertEqual(400, self.request('/api/notes', dict(self.note, id='../escape'))[0])

    def test_note_cover_replace_remove_and_legacy_fallback(self):
        self.request('/api/notes', self.note)
        folder = laser.DATA / 'photos' / self.note['id']
        folder.mkdir(parents=True)
        path = '/api/photos/' + self.note['id']
        def cover():
            return self.request('/api/notes')[1][0]['cover']
        self.assertIsNone(cover())
        original = b'\xff\xd8\xfflegacy'
        key = laser.digest(original)
        (folder / key).write_bytes(original)
        self.assertEqual(key, cover())
        replacement = self.request(path, {'data': base64.b64encode(b'\xff\xd8\xffnew').decode()})[1]['id']
        self.assertEqual(replacement, cover())
        self.assertEqual([replacement], self.request(path + "?cover=1")[1])
        self.assertEqual(415, self.request(path, {'data': 'PHN2Zz4='})[0])
        self.assertEqual(replacement, cover())
        self.assertEqual(200, self.request(path, {'removeCover': True})[0])
        self.assertIsNone(cover())
        self.assertEqual([], self.request(path + "?cover=1")[1])
        self.assertEqual(original, self.request(path + '/' + key)[1])

    def test_git_snapshot_and_push(self):
        self.request('/api/notes', self.note)
        (laser.DATA / 'config.json').write_text(json.dumps(dict(vault=str(laser.VAULT))))
        (laser.VAULT / 'photo.png').write_bytes(b'photo')
        (laser.VAULT / '.secret.md').write_text('private')
        env = {**os.environ, 'LASER_DATA': str(laser.DATA)}
        repo = laser.DATA / 'markdown-backup'
        bare = Path(self.tmp.name) / 'remote.git'
        def run(*args):
            return subprocess.check_output(args, env=env, stderr=subprocess.STDOUT, text=True)
        args = [sys.executable, str(ROOT / 'scripts/backup.py')]
        run(*args)
        run('git', 'init', '--bare', '-b', 'main', str(bare))
        run('git', '-C', str(repo), 'remote', 'add', 'origin', str(bare))
        run(*args)
        tracked = run('git', '-C', str(bare), 'ls-tree', '-r', '--name-only', 'main').splitlines()
        self.assertEqual(1, len(tracked))
        self.assertTrue(tracked[0].endswith('.md'))
        self.assertIn('1 cup oil', run('git', '-C', str(bare), 'show', 'main:' + tracked[0]))


if __name__ == '__main__':
    unittest.main()
