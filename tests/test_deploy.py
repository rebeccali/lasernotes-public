from email.message import Message
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import deploy


class AndroidRelease(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.data = Path(folder.name)
        self.old_apk = b'previous APK'
        self.new_apk = b'next APK'
        self.pin = 'a' * 64
        self.apk = self.data / deploy.APK
        self.apk.write_bytes(self.old_apk)
        (self.data / 'android-signing.sha256').write_text(self.pin + '\n')
        self.apk_url = deploy.RELEASE_DOWNLOADS + 'android-test/' + deploy.APK
        self.checksum_url = self.apk_url + '.sha256'
        self.etag = '"android-test"'
        self.now = 10_000
        for mock in (
            patch.object(deploy, 'DATA', self.data),
            patch.object(deploy.time, 'time', side_effect=lambda: self.now),
        ):
            mock.start()
            self.addCleanup(mock.stop)
        self.responses = {
            deploy.LATEST_RELEASE: json.dumps({
                'tag_name': 'android-test',
                'assets': [
                    {'name': deploy.APK, 'browser_download_url': self.apk_url},
                    {'name': deploy.APK + '.sha256', 'browser_download_url': self.checksum_url},
                ],
            }).encode(),
            self.checksum_url: f'{hashlib.sha256(self.new_apk).hexdigest()}  {deploy.APK}\n'.encode(),
            self.apk_url: self.new_apk,
        }
        network = patch.object(deploy, 'urlopen', side_effect=self.response)
        self.network = network.start()
        self.addCleanup(network.stop)
        verifier = patch.object(deploy.subprocess, 'run', side_effect=self.verify)
        self.verifier = verifier.start()
        self.addCleanup(verifier.stop)

    def response(self, request, *, timeout):
        response = io.BytesIO(self.responses[request.full_url])
        response.headers = {'ETag': self.etag}
        return response

    def http_error(self, code, headers=None):
        message = Message()
        for name, value in (headers or {}).items():
            message[name] = str(value)
        return HTTPError(deploy.LATEST_RELEASE, code, '', message, io.BytesIO())

    def verify(self, args, **kwargs):
        self.assertEqual(Path(args[-1]).read_bytes(), self.new_apk)
        self.assertEqual(self.apk.read_bytes(), self.old_apk)
        return subprocess.CompletedProcess(args, 0, f'Signer #1 certificate SHA-256 digest: {self.pin}\n')

    def test_new_apk_replaces_old_after_verification(self):
        deploy.update_apk(self.data)
        self.verifier.assert_called_once()
        self.assertEqual(self.apk.read_bytes(), self.new_apk)
        self.assertEqual(sorted(path.name for path in self.data.iterdir()),
                         ['LaserNotes.apk', 'android-signing.sha256'])

    def test_current_apk_skips_download(self):
        self.apk.write_bytes(self.new_apk)
        deploy.update_apk(self.data)
        self.assertEqual([call.args[0].full_url for call in self.network.call_args_list],
                         [deploy.LATEST_RELEASE, self.checksum_url])
        self.verifier.assert_not_called()

    def test_bad_checksum_keeps_old_apk(self):
        self.responses[self.apk_url] = b'corrupted APK'
        with self.assertRaisesRegex(ValueError, 'checksum mismatch'):
            deploy.update_apk(self.data)
        self.verifier.assert_not_called()
        self.assertEqual(self.apk.read_bytes(), self.old_apk)

    def test_wrong_certificate_keeps_old_apk(self):
        (self.data / 'android-signing.sha256').write_text('b' * 64)
        with self.assertRaisesRegex(ValueError, 'certificate does not match'):
            deploy.update_apk(self.data)
        self.assertEqual(self.apk.read_bytes(), self.old_apk)

    def test_invalid_apk_signature_keeps_old_apk(self):
        self.verifier.side_effect = None
        self.verifier.return_value = subprocess.CompletedProcess([], 1)
        with self.assertRaisesRegex(ValueError, 'could not verify'):
            deploy.update_apk(self.data)
        self.assertEqual(self.apk.read_bytes(), self.old_apk)

    def test_network_error_is_logged_and_keeps_old_apk(self):
        def failed_download(request, *, timeout):
            if request.full_url == self.apk_url:
                raise URLError('unavailable')
            return self.response(request, timeout=timeout)

        self.network.side_effect = failed_download
        log = io.StringIO()
        with patch.object(deploy, 'DATA', self.data), patch.object(sys, 'stderr', log):
            deploy.refresh_apk()
        self.assertIn('Android APK update failed', log.getvalue())
        self.verifier.assert_not_called()
        self.assertEqual(self.apk.read_bytes(), self.old_apk)

    def test_missing_pin_skips_network(self):
        (self.data / 'android-signing.sha256').unlink()
        deploy.update_apk(self.data)
        self.network.assert_not_called()

    def test_release_checks_are_throttled(self):
        deploy.refresh_apk()
        self.network.reset_mock()
        self.now += deploy.RELEASE_INTERVAL - 1
        deploy.refresh_apk()
        self.network.assert_not_called()
        self.now += 1
        deploy.refresh_apk()
        self.assertEqual(self.network.call_args_list[0].args[0].full_url, deploy.LATEST_RELEASE)

    def test_etag_not_modified_skips_asset_downloads(self):
        deploy.refresh_apk()
        self.network.reset_mock()
        self.network.side_effect = self.http_error(304)
        self.now += deploy.RELEASE_INTERVAL
        deploy.refresh_apk()
        self.network.assert_called_once()
        self.assertEqual(self.network.call_args.args[0].get_header('If-none-match'), self.etag)
        self.verifier.assert_called_once()
        self.assertEqual(self.apk.read_bytes(), self.new_apk)

    def test_rate_limit_backoff_applies_even_after_deploy(self):
        cases = (
            (403, {'X-RateLimit-Reset': self.now + 1800}),
            (429, {'Retry-After': 1800}),
        )
        start = self.now
        for code, headers in cases:
            with self.subTest(code=code):
                self.now = start
                self.network.reset_mock()
                self.network.side_effect = self.http_error(code, headers)
                with patch.object(sys, 'stderr', io.StringIO()):
                    deploy.refresh_apk()
                self.network.assert_called_once()
                self.network.reset_mock()
                self.network.side_effect = self.response
                self.now += 1799
                deploy.refresh_apk(force=True)
                self.network.assert_not_called()
                self.now += 1
                deploy.refresh_apk()
                self.assertEqual(self.network.call_args_list[0].args[0].full_url, deploy.LATEST_RELEASE)
                (self.data / 'android-release.json').unlink()

    def test_identical_failures_and_recovery_are_logged_once(self):
        self.network.side_effect = URLError('unavailable')
        errors = io.StringIO()
        output = io.StringIO()
        with patch.object(sys, 'stderr', errors), patch.object(sys, 'stdout', output):
            deploy.refresh_apk()
            self.now += deploy.RELEASE_INTERVAL
            deploy.refresh_apk()
            self.network.side_effect = self.response
            self.now += deploy.RELEASE_INTERVAL
            deploy.refresh_apk()
            self.now += deploy.RELEASE_INTERVAL
            deploy.refresh_apk()
        self.assertEqual(errors.getvalue().splitlines(),
                         ['Android APK update failed: <urlopen error unavailable>'])
        self.assertEqual(output.getvalue().count('Android APK update recovered'), 1)

    def test_successful_deploy_checks_release_immediately(self):
        deploy.refresh_apk()
        self.network.reset_mock()
        with patch.object(deploy, 'git', side_effect=['main', '', 'old', '', 'new', '', '']), \
                patch.object(deploy, 'test_revision'), patch.object(deploy, 'restart') as restart:
            deploy.main()
        restart.assert_called_once()
        self.assertEqual(self.network.call_args_list[0].args[0].full_url, deploy.LATEST_RELEASE)
