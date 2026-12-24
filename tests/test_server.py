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
import time
import unittest
from unittest.mock import patch
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'server'))
import laser


TAILSCALE = "https://mini.test"
CLOUDFLARE = "https://notes.example.com"


class Notebook(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name).resolve()
        laser.DATA = root / 'data'
        laser.DATA.mkdir()
        self.vault = root / 'vault'
        self.vault.mkdir()
        self.token = uuid.uuid4().hex
        laser.USERS = {'owner': dict(name='Owner', vault=str(self.vault),
                                     key_hash=laser.digest(self.token.encode()))}
        laser.SESSIONS.clear()
        laser.FAILURES.clear()
        laser.ORIGINS = {TAILSCALE, CLOUDFLARE}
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
        code, _, cookie = self.request('/api/login', {}, headers={'Origin': TAILSCALE})
        self.assertEqual(200, code)
        for flag in ('HttpOnly', 'SameSite=Strict', 'Secure'):
            self.assertIn(flag, cookie)
        h = {'Cookie': cookie.split(';')[0], 'Origin': 'https://other.test'}
        self.assertEqual(403, self.request('/api/notes', self.note, False, h)[0])
        h['Origin'] = TAILSCALE
        self.assertEqual(200, self.request('/api/notes', self.note, False, h)[0])
        self.assertEqual(200, self.request('/api/logout', {}, False, h)[0])
        self.assertEqual(401, self.request('/api/notes', auth=False, headers=h)[0])

    def test_multiple_origins_and_native_auth(self):
        for origin in (TAILSCALE, CLOUDFLARE):
            note = dict(self.note, id=str(uuid.uuid4()))
            code, _, cookie = self.request('/api/login', {}, headers={'Origin': origin})
            self.assertEqual(200, code)
            session = {'Origin': origin, 'Cookie': cookie.split(';')[0]}
            self.assertEqual(200, self.request('/api/notes', note, False, session)[0])
            with patch.dict(os.environ, LASER_AUTO_DEPLOY='0'):
                self.assertEqual(503, self.request('/api/check-updates', {}, False, session)[0])
            self.assertEqual(403, self.request('/api/users', {}, False, {**session, 'Origin': ''})[0])
        for origin in ('', 'null', 'https://elsewhere.test'):
            self.assertEqual(403, self.request('/api/notes', self.note, headers={'Origin': origin})[0])
        self.assertEqual(200, self.request('/api/notes', self.note)[0])
        self.assertEqual(401, self.request('/api/notes', self.note, headers={'Authorization': 'Bearer revoked'})[0])

    def test_login_rate_limit_applies_only_to_wrong_keys(self):
        path = '/api/login'
        bad = {'Origin': CLOUDFLARE, 'Authorization': 'Bearer wrong'}
        for _ in range(10):
            self.assertEqual(401, self.request(path, {}, headers=bad)[0])
        self.assertEqual(429, self.request(path, {}, headers=bad)[0])
        self.assertEqual(200, self.request(path, {}, headers={'Origin': TAILSCALE})[0])

    def test_origin_config_cli(self):
        config = laser.DATA / 'config.json'
        legacy = dict(laser.USERS['owner'], origin=TAILSCALE)
        config.write_text(json.dumps(legacy))
        self.assertEqual({TAILSCALE}, laser.configured_origins(legacy))

        def cli(*args):
            return subprocess.run([sys.executable, str(ROOT / 'server/laser.py'), *args],
                                  env={**os.environ, 'LASER_DATA': str(laser.DATA)},
                                  capture_output=True, text=True)

        for invalid in ('http://notes.example.com', 'https://Notes.example.com',
                        CLOUDFLARE + '/', CLOUDFLARE + '?', CLOUDFLARE + '#',
                        CLOUDFLARE + ':443', CLOUDFLARE + ':0', CLOUDFLARE + ':08443',
                        CLOUDFLARE + ':', CLOUDFLARE + ':65536', 'https://::1',
                        'https://[::1]extra', 'https://user@notes.example.com'):
            for action in ('add-origin', 'remove-origin'):
                with self.subTest(action=action, invalid=invalid):
                    result = cli(action, invalid)
                    self.assertNotEqual(0, result.returncode)
                    self.assertIn('canonical HTTPS origin', result.stderr)
        self.assertEqual(legacy, json.loads(config.read_text()))

        ipv6 = 'https://[::1]:8443'
        for origin in (CLOUDFLARE, ipv6):
            result = cli('add-origin', origin)
            self.assertEqual(0, result.returncode, result.stderr)
        updated = json.loads(config.read_text())
        self.assertNotIn('origin', updated)
        self.assertEqual({TAILSCALE, CLOUDFLARE, ipv6}, laser.configured_origins(updated))
        self.assertEqual(laser.accounts(legacy), laser.accounts(updated))
        self.assertEqual(0, cli('remove-origin', ipv6).returncode)
        result = cli('remove-origin', ipv6)
        self.assertNotEqual(0, result.returncode)
        self.assertIn('Origin is not configured', result.stderr)
        self.assertEqual(0, cli('remove-origin', CLOUDFLARE).returncode)
        self.assertEqual([TAILSCALE], json.loads(config.read_text())['origins'])

        config.unlink()
        result = cli('setup', '--vault', str(self.vault), '--origin', TAILSCALE)
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([TAILSCALE], json.loads(config.read_text())['origins'])

    def test_update_check_requires_paired_browser_and_starts_deploy_agent(self):
        path = '/api/check-updates'
        origin = {'Origin': TAILSCALE}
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
        _, _, cookie = self.request('/api/login', {}, headers={'Origin': TAILSCALE})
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
        f, = self.vault.glob('*.md')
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
        self.assertEqual(len(list(self.vault.iterdir())), 1)
        (self.vault / 'alias.md').symlink_to(Path(__file__))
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

    def add_second(self):
        other = laser.DATA / 'users/second/vault'
        other.mkdir(parents=True)
        key = uuid.uuid4().hex
        laser.USERS['second'] = dict(vault=str(other), name='Second', key_hash=laser.digest(key.encode()))
        self.second = {'Authorization': 'Bearer ' + key}
        return other

    def test_directory_sessions_and_account_boundary(self):
        self.add_second()
        self.assertEqual(401, self.request('/api/users', auth=False)[0])
        directory = self.request('/api/users', headers=self.second)[1]
        self.assertEqual(directory, {'me': 'second', 'users': [{'id': 'owner', 'name': 'Owner'},
                                                               {'id': 'second', 'name': 'Second'}]})
        self.request('/api/notes', self.note)
        for headers, expected in [({}, 1), (self.second, 0)]:
            code, _, cookie = self.request('/api/login', {}, headers={**headers, 'Origin': TAILSCALE})
            self.assertEqual(200, code)
            session = {'Cookie': cookie.split(';')[0], 'Origin': TAILSCALE}
            self.assertEqual(expected, len(self.request('/api/notes', auth=False, headers=session)[1]))
        self.assertEqual(403, self.request('/api/check-updates', {}, False, session)[0])
        self.assertEqual(401, self.request('/api/notes', self.note, False, {**session, 'X-Laser-User': 'owner'})[0])
        self.assertEqual(401, self.request('/api/users', headers={**session, 'Authorization': 'Bearer bad'})[0])

    def browser(self, key):
        headers = {'Authorization': 'Bearer ' + key, 'Origin': TAILSCALE}
        code, _, cookie = self.request('/api/login', {}, headers=headers)
        self.assertEqual(200, code)
        return {'Cookie': cookie.split(';')[0], 'Origin': TAILSCALE}

    def owner_browser(self):
        self.config = laser.DATA / 'config.json'
        self.config.write_text(json.dumps(dict(laser.USERS['owner'], origin=TAILSCALE)))
        return self.browser(self.token)

    def test_user_controls_require_owner_browser(self):
        owner = self.owner_browser()
        add = dict(action='add-user', user='sam', name='Sam')
        _, created, _ = self.request('/api/users', add, False, owner)
        guest = self.browser(created['key'])
        for path in ('/users', '/users.js'):
            self.assertEqual(401, self.request(path, auth=False)[0])
            self.assertEqual(403, self.request(path)[0])
            self.assertEqual(403, self.request(path, None, False, guest)[0])
            self.assertEqual(200, self.request(path, None, False, owner)[0])

        original = self.config.read_bytes()
        rotate = dict(action='rotate-key', user='owner')
        for headers, status in [
            ({'Origin': TAILSCALE}, 401),
            ({'Cookie': owner['Cookie']}, 403),
            ({**owner, 'Origin': 'https://other.test'}, 403),
            ({'Origin': TAILSCALE, 'Authorization': 'Bearer ' + self.token}, 403),
            (guest, 403),
            ({**guest, 'X-Laser-User': 'owner'}, 401),
        ]:
            self.assertEqual(status, self.request('/api/users', rotate, False, headers)[0])
        self.assertEqual(original, self.config.read_bytes())
        self.assertEqual({'me': 'sam', 'users': [{'id': 'owner', 'name': 'Owner'},
                                                  {'id': 'sam', 'name': 'Sam'}]},
                         self.request('/api/users', None, False, guest)[1])

    def test_manage_users_preserves_notes_and_revokes_only_replaced_keys(self):
        owner = self.owner_browser()
        def change(action, user, **fields):
            data = dict(action=action, user=user, **fields)
            code, result, _ = self.request('/api/users', data, False, owner)
            self.assertEqual(200, code)
            self.assertEqual(laser.USERS, laser.accounts(json.loads(self.config.read_text())))
            if 'key' in result:
                self.assertNotIn(result['key'], self.config.read_text())
            return result

        self.request('/api/notes', self.note)
        key = change('add-user', 'sam', name='Sam')['key']
        self.assertTrue((laser.DATA / 'users/sam/vault').is_dir())
        one, two = self.browser(key), self.browser(key)
        self.assertEqual([], self.request('/api/notes', None, False, one)[1])
        self.request('/api/shares/' + self.note['id'], dict(user='sam', enabled=True))
        change('set-name', 'owner', name='Alex')
        renamed = change('set-name', 'sam', name=' Sam Lee ')
        self.assertEqual({'me': 'owner', 'users': [{'id': 'owner', 'name': 'Alex'},
                                                    {'id': 'sam', 'name': 'Sam Lee'}]}, renamed)
        self.assertEqual(self.note['id'], self.request('/api/notes', None, False, one)[1][0]['id'])
        replacement = change('rotate-key', 'sam')['key']
        for headers in (one, two, {'Authorization': 'Bearer ' + key}):
            self.assertEqual(401, self.request('/api/notes', None, False, headers)[0])
        guest = self.browser(replacement)
        other_owner = self.browser(self.token)
        new_owner = change('rotate-key', 'owner')['key']
        for headers in (owner, other_owner, {'Authorization': 'Bearer ' + self.token}):
            self.assertEqual(401, self.request('/api/notes', None, False, headers)[0])
        for headers in (guest, self.browser(new_owner)):
            self.assertEqual(self.note['id'], self.request('/api/notes', None, False, headers)[1][0]['id'])

    def invite(self, owner, user='owner'):
        status, result, _ = self.request('/api/users', dict(action='create-invite', user=user), False, owner)
        self.assertEqual(200, status)
        return result

    def redeem(self, invite, headers=None):
        return self.request('/api/redeem', dict(invite=invite), False, headers)

    def test_invite_redeems_once_and_preserves_existing_key(self):
        owner = self.owner_browser()  # Legacy config has neither invites nor device hashes.
        _, created, _ = self.request('/api/users', dict(action='add-user', user='sam', name='Sam'), False, owner)
        invite = self.invite(owner, 'sam')['invite']
        self.assertNotIn(invite, self.config.read_text())
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            results = list(pool.map(self.redeem, [invite, invite]))
        success, failure = sorted(results)
        code, result, cookie = success
        self.assertEqual(200, code)
        self.assertEqual('sam', result['user'])
        self.assertEqual(TAILSCALE, result['origin'])
        self.assertIsNone(cookie)
        self.assertEqual((401, {'error': 'This invite link has expired or was already used. Ask for a new one.'}, None),
                         failure)
        for key in (created['key'], result['key']):
            headers = {'Authorization': 'Bearer ' + key}
            self.assertEqual('sam', self.request('/api/users', auth=False, headers=headers)[1]['me'])
            self.assertNotIn(key, self.config.read_text())
        self.assertNotIn(invite, self.config.read_text())
        self.assertEqual(laser.USERS, laser.accounts(json.loads(self.config.read_text())))

    def test_invite_expiry_replacement_and_pruning(self):
        owner = self.owner_browser()
        old = self.invite(owner)['invite']
        new = self.invite(owner)['invite']
        self.assertEqual(401, self.redeem(old)[0])
        with patch('accounts.time.time', return_value=time.time() + 86401):
            self.assertEqual(401, self.redeem(new)[0])
            self.request('/api/users', dict(action='add-user', user='sam', name='Sam'), False, owner)
            self.invite(owner, 'sam')
        self.assertNotIn('owner', json.loads(self.config.read_text())['invites'])

    def test_rotate_revokes_invite_device_key_and_browser_session(self):
        owner = self.owner_browser()
        invite = self.invite(owner)['invite']
        status, result, cookie = self.redeem(invite, {'Origin': TAILSCALE})
        self.assertEqual(200, status)
        for flag in ('HttpOnly', 'SameSite=Strict', 'Secure'):
            self.assertIn(flag, cookie)
        browser = {'Cookie': cookie.split(';')[0]}
        self.assertEqual('owner', self.request('/api/users', auth=False, headers=browser)[1]['me'])
        invite = self.invite(owner)['invite']
        action = dict(action='rotate-key', user='owner')
        self.assertEqual(200, self.request('/api/users', action, False, owner)[0])
        self.assertEqual(401, self.redeem(invite)[0])
        self.assertEqual(401, self.request('/api/notes', auth=False, headers=browser)[0])
        self.assertEqual(401, self.request('/api/notes', headers={'Authorization': 'Bearer ' + result['key']})[0])
        self.assertFalse(json.loads(self.config.read_text()).get('device_hashes'))

    def test_redeem_for_older_app_returns_device_key_without_browser_session(self):
        owner = self.owner_browser()
        invite = self.invite(owner)['invite']
        origin = {'Origin': TAILSCALE}
        for invalid in ({'session': False}, {'invite': 3}, {'invite': invite, 'session': 0},
                        {'invite': invite, 'session': None}, {'invite': invite, 'extra': False}):
            self.assertEqual(400, self.request('/api/redeem', invalid, False, origin)[0])
        payload = {'invite': invite, 'session': False}
        untrusted = {'Origin': 'https://untrusted.test'}
        self.assertEqual(403, self.request('/api/redeem', payload, False, untrusted)[0])
        status, result, cookie = self.request('/api/redeem', payload, False, origin)
        self.assertEqual(200, status)
        self.assertIsNone(cookie)
        self.assertEqual(TAILSCALE, result['origin'])
        headers = {'Authorization': 'Bearer ' + result['key']}
        self.assertEqual('owner', self.request('/api/users', auth=False, headers=headers)[1]['me'])
        self.assertEqual(401, self.redeem(invite, origin)[0])

    def test_redeem_rejects_untrusted_origin_and_shares_login_limit(self):
        owner = self.owner_browser()
        config = json.loads(self.config.read_text())
        config['origins'] = [TAILSCALE, CLOUDFLARE]
        self.config.write_text(json.dumps(config))
        alternate = {**owner, 'Origin': CLOUDFLARE}
        result = self.invite(alternate)
        self.assertEqual(CLOUDFLARE, result['origin'])
        invite = result['invite']
        self.assertEqual(403, self.redeem(invite, {'Origin': 'https://untrusted.test'})[0])
        for _ in range(10):
            self.assertEqual(401, self.redeem('A' * 43)[0])
        self.assertEqual(429, self.redeem('A' * 43)[0])
        bad_login = {'Origin': TAILSCALE, 'Authorization': 'Bearer wrong'}
        self.assertEqual(429, self.request('/api/login', {}, headers=bad_login)[0])
        status, result, cookie = self.redeem(invite, {'Origin': CLOUDFLARE})
        self.assertEqual(200, status)
        self.assertEqual(CLOUDFLARE, result['origin'])
        self.assertIsNotNone(cookie)

    def test_key_replaced_during_save(self):
        owner = self.owner_browser()
        started, resume = threading.Event(), threading.Event()
        read = laser.Handler.read_object

        def paused_read(handler, limit):
            if handler.path == '/api/notes':
                started.set()
                if not resume.wait(5):
                    raise TimeoutError()
            return read(handler, limit)

        with patch.object(laser.Handler, 'read_object', paused_read), concurrent.futures.ThreadPoolExecutor(1) as pool:
            saving = pool.submit(self.request, '/api/notes', self.note)
            try:
                self.assertTrue(started.wait(5))
                rotate = dict(action='rotate-key', user='owner')
                self.assertEqual(200, self.request('/api/users', rotate, False, owner)[0])
            finally:
                resume.set()
            self.assertEqual(401, saving.result()[0])
        self.assertEqual([], list(self.vault.glob('*.md')))

    def test_invalid_account_changes_leave_configuration_untouched(self):
        owner = self.owner_browser()
        original = self.config.read_bytes()
        add = dict(action='add-user', user='sam', name='Sam')
        for invalid in [
            dict(add, user='../outside'), dict(add, user='owner'), dict(add, user=None),
            dict(add, name='OWNER'), dict(add, name=' '), dict(add, name='a\nb'),
            dict(add, name='a' * 65), dict(add, name=[]), dict(add, vault=str(self.vault)),
            dict(add, key_hash='x'), dict(add, action='setup'), dict(add, action='set-name'),
            dict(action='set-name', user='owner'), dict(action='rotate-key', user='unknown'),
            dict(action='rotate-key', user='owner', name='Unexpected'),
        ]:
            self.assertEqual(400, self.request('/api/users', invalid, False, owner)[0])
        self.assertEqual(original, self.config.read_bytes())
        self.assertFalse((laser.DATA / 'users').exists())
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            codes = pool.map(lambda _: self.request('/api/users', add, False, owner)[0], range(2))
            self.assertEqual([200, 400], sorted(codes))
        self.assertEqual(laser.USERS, laser.accounts(json.loads(self.config.read_text())))

    def test_collaboration_and_revocation(self):
        other = self.add_second()
        original = self.request('/api/notes', dict(self.note, sharedWith=['second']))[1]
        share = '/api/shares/' + original['id']
        def guest(url, data=None):
            return self.request(url, data, headers=self.second)[:2]
        self.assertEqual([], guest('/api/notes')[1])
        self.assertEqual(404, guest('/api/notes', original)[0])
        self.assertEqual(404, guest('/api/notes', self.note)[0])
        self.assertEqual(404, guest(share, {'user': 'owner', 'enabled': True})[0])
        for user in ['owner', 'unknown']:
            self.assertEqual(400, self.request(share, dict(user=user, enabled=True))[0])
        granted = self.request(share, dict(user='second', enabled=True))[1]
        self.assertEqual(['second'], granted['sharedWith'])
        visible, = guest('/api/notes')[1]
        self.assertFalse(visible['mine'])
        self.assertEqual('Owner', visible['ownerName'])
        for state in ('archived', 'trash'):
            self.assertEqual(403, guest('/api/notes', dict(visible, mine=True, state=state))[0])
        self.assertEqual(403, guest(share, dict(user='owner', enabled=True))[0])
        status, edited = guest('/api/notes', dict(visible, body='Edited together', mine=True))
        self.assertEqual(200, status)
        self.assertFalse(edited['mine'])
        self.assertEqual(409, self.request('/api/notes', original)[0])
        self.assertEqual('Edited together', self.request('/api/notes')[1][0]['body'])
        self.assertEqual([], list(other.glob('*.md')))
        self.assertEqual(1, len(list(self.vault.glob('*.md'))))
        self.request(share, dict(user='second', enabled=False))
        self.assertEqual([], guest('/api/notes')[1])
        self.assertEqual(404, guest('/api/notes', edited)[0])
        self.assertEqual([], list(other.glob('*.md')))

    def test_owner_can_share_in_reverse_and_moving_ends_sharing(self):
        self.add_second()
        path = '/api/shares/' + self.note['id']
        note = self.request('/api/notes', self.note, headers=self.second)[1]
        self.assertEqual([], self.request('/api/notes')[1])
        for state in ['archived', 'trash']:
            self.request(path, dict(user='owner', enabled=True), headers=self.second)
            self.assertEqual('Second', self.request('/api/notes')[1][0]['ownerName'])
            note = self.request('/api/notes', dict(note, state=state), headers=self.second)[1]
            self.assertEqual([], self.request('/api/notes')[1])
            note = self.request('/api/notes', dict(note, state='active'), headers=self.second)[1]
            self.assertEqual([], self.request('/api/notes')[1])

    def test_plain_markdown_filename_reuse_does_not_renew_sharing(self):
        other = self.add_second()
        path = self.vault / 'List.md'
        path.write_text('First')
        (other / path.name).write_text('Separate')
        note, = self.request('/api/notes')[1]
        share = '/api/shares/' + note['id']
        self.assertEqual(200, self.request(share, dict(user='second', enabled=True))[0])
        self.assertEqual(2, len(self.request('/api/notes', headers=self.second)[1]))
        path.write_text('Private replacement')
        remaining, = self.request('/api/notes', headers=self.second)[1]
        self.assertEqual('Separate', remaining['body'])
        private, = self.request('/api/notes')[1]
        self.assertEqual([], private['sharedWith'])
        self.assertEqual(200, self.request('/api/notes', private)[0])
        self.assertEqual([remaining], self.request('/api/notes', headers=self.second)[1])

    def test_photo_access_follows_current_share_only(self):
        self.add_second()
        self.request('/api/notes', self.note)
        path = '/api/photos/' + self.note['id']
        share = '/api/shares/' + self.note['id']
        photo = dict(data=base64.b64encode(b'\xff\xd8\xffphoto').decode())
        old = self.request(path, photo)[1]['id']
        photo['data'] = base64.b64encode(b'\xff\xd8\xffnew').decode()
        current = self.request(path, photo)[1]['id']
        def denied():
            for url, payload in [(path, None), (path + '/' + current, None), (path, photo),
                                 (path, {'removeCover': True})]:
                self.assertEqual(404, self.request(url, payload, headers=self.second)[0])
        denied()
        self.request(share, dict(user='second', enabled=True))
        self.assertEqual([current], self.request(path, headers=self.second)[1])
        self.assertEqual(200, self.request(path + '/' + current, headers=self.second)[0])
        self.assertEqual(404, self.request(path + '/' + old, headers=self.second)[0])
        self.assertEqual(200, self.request(path, photo, headers=self.second)[0])
        self.request(share, dict(user='second', enabled=False))
        denied()

    def test_legacy_config_add_user_rotate_and_separate_backups(self):
        config = laser.DATA / 'config.json'
        primary = laser.USERS['owner']
        config.write_text(json.dumps(dict(vault=primary['vault'], key_hash=primary['key_hash'], origin=TAILSCALE)))
        env = {**os.environ, 'LASER_DATA': str(laser.DATA)}
        def cli(*args):
            return subprocess.run([sys.executable, str(ROOT / 'server/laser.py'), *args],
                                  env=env, capture_output=True)
        self.assertNotEqual(0, cli('add-user', '--user', '../outside').returncode)
        self.assertEqual(0, cli('add-user', '--user', 'second', '--name', 'Second').returncode)
        self.assertNotEqual(0, cli('add-user', '--user', 'second').returncode)
        users = laser.accounts(json.loads(config.read_text()))
        self.assertEqual(primary, users['owner'])
        self.assertEqual(0, cli('rotate-key', '--user', 'second').returncode)
        changed = laser.accounts(json.loads(config.read_text()))
        self.assertEqual(primary, changed['owner'])
        self.assertNotEqual(users['second']['key_hash'], changed['second']['key_hash'])
        for user, item in users.items():
            (Path(item['vault']) / 'note.md').write_text(user)
        subprocess.run([sys.executable, str(ROOT / 'scripts/backup.py')], env=env, check=True, capture_output=True)
        for user in users:
            self.assertEqual(user, (laser.user_data(user) / 'markdown-backup/notes/note.md').read_text())

    def test_git_snapshot_and_push(self):
        self.request('/api/notes', self.note)
        (laser.DATA / 'config.json').write_text(json.dumps(dict(vault=str(self.vault))))
        (self.vault / 'photo.png').write_bytes(b'photo')
        (self.vault / '.secret.md').write_text('private')
        env = {**os.environ, 'LASER_DATA': str(laser.DATA)}
        repo = laser.DATA / 'markdown-backup'
        bare = Path(self.tmp.name) / 'remote.git'
        def run(*args):
            return subprocess.check_output(args, env=env, stderr=subprocess.STDOUT, text=True)
        args = [sys.executable, str(ROOT / 'scripts/backup.py')]
        run(*args)
        run('git', 'init', '--bare', '-b', 'main', str(bare))
        # This remote lives in the temporary test directory. Machine-wide
        # push hooks for deployment branches should not run against it.
        run('git', '-C', str(repo), 'config', 'core.hooksPath', str(Path(self.tmp.name) / 'hooks'))
        run('git', '-C', str(repo), 'remote', 'add', 'origin', str(bare))
        run(*args)
        tracked = run('git', '-C', str(bare), 'ls-tree', '-r', '--name-only', 'main').splitlines()
        self.assertEqual(1, len(tracked))
        self.assertTrue(tracked[0].endswith('.md'))
        self.assertIn('1 cup oil', run('git', '-C', str(bare), 'show', 'main:' + tracked[0]))


if __name__ == '__main__':
    unittest.main()
