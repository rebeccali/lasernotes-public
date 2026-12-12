#!/usr/bin/env python3
"""Install login agents on the target Mac after running laser.py setup."""
import argparse
import json
import os
from pathlib import Path
import plistlib
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'server'))
from laser import DATA, atomic

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--auto-deploy', action='store_true',
                        help='Poll origin/main in this dedicated Git checkout')
    options = parser.parse_args()
    os.umask(0o077)
    if sys.platform != 'darwin' or not (DATA / 'config.json').is_file():
        sys.exit('Run setup on the target Mac first.')
    vault = Path(json.loads((DATA / 'config.json').read_text())['vault'])
    if not vault.is_dir():
        sys.exit('Vault folder unavailable')
    if options.auto_deploy:
        branch = subprocess.check_output(['git', 'branch', '--show-current'], cwd=ROOT, text=True)
        if branch.strip() != 'main':
            sys.exit('Check out main in the dedicated deployment clone.')
        subprocess.run(['git', 'ls-remote', '--exit-code', 'origin', 'refs/heads/main'],
                       cwd=ROOT, check=True, env={**os.environ, 'GIT_TERMINAL_PROMPT': '0',
                                                'GIT_SSH_COMMAND': 'ssh -o BatchMode=yes'})
    agents = Path.home() / 'Library/LaunchAgents'
    agents.mkdir(exist_ok=True)
    domain = 'gui/' + str(os.getuid())
    services = [
        ('server', ['server/laser.py', 'serve'], {'KeepAlive': True}),
        ('backup', ['scripts/backup.py'], {'StartInterval': 300}),
    ]
    if options.auto_deploy:
        services.append(('deploy', ['scripts/deploy.py'], {'StartInterval': 60}))
    for service, args, settings in services:
        label = 'dev.lasernotes.' + service
        config = dict(Label=label, ProgramArguments=[sys.executable, str(ROOT / args[0]), *args[1:]],
                      EnvironmentVariables={'LASER_DATA': str(DATA)}, RunAtLoad=True,
                      StandardErrorPath=str(DATA / (service + '.log')), **settings)
        if service == 'server' and options.auto_deploy:
            config['EnvironmentVariables']['LASER_AUTO_DEPLOY'] = '1'
        if service == 'deploy':
            config['EnvironmentVariables'].update(GIT_TERMINAL_PROMPT='0',
                                                  GIT_SSH_COMMAND='ssh -o BatchMode=yes')
            config['StandardErrorPath'] = config['StandardOutPath'] = str(DATA / 'deploy.log')
        dest = agents / (label + '.plist')
        atomic(dest, plistlib.dumps(config))
        subprocess.run(['launchctl', 'bootout', domain + '/' + label], capture_output=True)
        subprocess.run(['launchctl', 'bootstrap', domain, str(dest)], check=True)
        print('Installed', label)
