"""Prove the hostexec scripts import cleanly as bare host scripts."""

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from automatic_stratagems import host_commands as hc
from automatic_stratagems import hostexec
from automatic_stratagems.scanner.capture import gamescope as sandbox_gamescope
from automatic_stratagems.shared.gamescope_target import (
    FlatpakGamescopeTarget, GAMESCOPECTL_PATH)
from automatic_stratagems.tests.package_loader import PACKAGE


class HostexecScriptTests(unittest.TestCase):
    def test_host_scripts_reach_argument_validation_with_only_the_stdlib(self):
        # -I ignores PYTHONPATH and -S removes site-packages, as on a bare host.
        for name, message in [('host_metadata.py', 'Expected --capture-target.'),
                              ('gamescope_flatpak.py', 'Missing host job arguments.')]:
            with self.subTest(script=name):
                result = subprocess.run(
                    [sys.executable, '-I', '-S', str(hostexec.script(name))],
                    cwd='/', capture_output=True, text=True, timeout=10)
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn(message, result.stderr)

    def test_capture_target_resolution_launches_the_hostexec_script(self):
        with patch(
                'automatic_stratagems.scanner.capture.command.run_command',
                return_value=b'{"kind":"native","socket":"/run/user/1000/gamescope-2"}'
        ) as run:
            sandbox_gamescope.resolve_gamescope_capture_target()
        command = run.call_args.args[0]
        self.assertEqual(command[0], '/usr/bin/python3')
        self.assertEqual(command[1], str(hostexec.script('host_metadata.py')))
        self.assertEqual(command[2], '--capture-target')

    def test_flatpak_capture_launches_the_hostexec_script(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            cache = root / 'cache'
            cache.mkdir()
            metadata = cache.stat()
            target = FlatpakGamescopeTarget(
                game_pid=100, game_start_time='1000', sandbox_pid=50,
                sandbox_start_time='500', instance_id='123',
                socket='/run/user/1000/gamescope-4', socket_dev=1, socket_ino=2,
                host_cache=str(cache), sandbox_cache='/steam/cache',
                cache_dev=metadata.st_dev, cache_ino=metadata.st_ino,
                gamescopectl=GAMESCOPECTL_PATH)
            with hc.create_host_job(base=root / 'jobs', hard_timeout=3, owner_id=PACKAGE) as job:
                output = job.path / 'gamescope-test' / 'capture.png'
                output.parent.mkdir(mode=0o700)
                with patch.dict(os.environ, hc.host_job_environment(job)), \
                     patch('automatic_stratagems.scanner.capture.command.run_command',
                           return_value=b'') as run:
                    sandbox_gamescope.capture_into_shared_path(
                        target, output, timeout=1, deadline=123.5)
            capture_argv = run.call_args_list[0].args[0]
            cleanup_argv = run.call_args_list[1].args[0]
        script = str(hostexec.script('gamescope_flatpak.py'))
        self.assertEqual(capture_argv[:2], ['/usr/bin/python3', script])
        self.assertEqual(cleanup_argv[:2], ['/usr/bin/python3', script])


if __name__ == '__main__':
    unittest.main()
