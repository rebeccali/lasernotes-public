"""Local account provisioning. Only the server operator can issue pairing keys."""
import hashlib
import json
from pathlib import Path
import re
import secrets
from urllib.parse import urlsplit

OWNER = 'owner'


def accounts(config):
    # Old installations keep the original paths, key hash and deterministic note IDs.
    primary = dict(vault=config['vault'], key_hash=config['key_hash'],
                   name=config.get('name', 'Owner'))
    return {OWNER: primary, **config.get('users', {})}


def configure(parser, args, data, atomic):
    path = data / 'config.json'
    if args.action == 'setup':
        if path.exists() or not args.origin or not args.vault:
            parser.error('Provide an existing vault and HTTPS origin for first-time setup')
        origin = urlsplit(args.origin)
        if origin.scheme != 'https' or not origin.hostname or origin.username or origin.password or args.origin != 'https://' + origin.netloc:
            parser.error('Use an HTTPS origin with no path or trailing slash')
        data.mkdir(parents=True, exist_ok=True)
    elif not path.exists():
        parser.error('Run setup first')

    import fcntl
    with (data / 'config.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if args.action == 'setup':
            if path.exists() or args.user != OWNER:
                parser.error('Setup creates the initial owner only')
            config = dict(origin=args.origin)
            target = config
            users = {}
        else:
            config = json.loads(path.read_text())
            users = accounts(config)
            if args.action == 'serve':
                return config
            if args.action == 'add-user':
                if not re.fullmatch('[a-z][a-z0-9_-]{0,31}', args.user) or args.user in users:
                    parser.error('Choose a new lowercase user ID beginning with a letter (max 32 characters)')
                target = {}
                config.setdefault('users', {})[args.user] = target
            else:
                if args.user not in users:
                    parser.error('Unknown user')
                target = config if args.user == OWNER else config['users'][args.user]

        if args.action == 'set-name' and not args.name:
            parser.error('Provide --name')
        name = (args.name or target.get('name', 'Owner' if args.user == OWNER else args.user)).strip()
        if not name or not name.isprintable() or len(name) > 64 or any(
                user != args.user and item['name'].casefold() == name.casefold() for user, item in users.items()):
            parser.error('Choose a unique display name of 1 to 64 characters')
        target['name'] = name

        if args.action in ('setup', 'add-user'):
            if args.vault:
                if not args.vault.is_dir():
                    parser.error('Vault directory unavailable')
                folder = args.vault.resolve() / 'LaserNotes'
            else:
                folder = data / 'users' / args.user / 'vault'
            if folder.is_symlink() or folder.resolve() != folder:
                parser.error('Choose a real vault folder')
            for item in users.values():
                other = Path(item['vault']).resolve()
                if folder == other or folder in other.parents or other in folder.parents:
                    parser.error('Each user needs a separate vault')
            if args.action == 'add-user' and folder.exists() and any(folder.iterdir()):
                parser.error('New users need an empty LaserNotes folder')
            folder.mkdir(parents=True, exist_ok=True)
            target['vault'] = str(folder)
        if args.action != 'set-name':
            key = secrets.token_urlsafe(32)
            target['key_hash'] = hashlib.sha256(key.encode()).hexdigest()
        atomic(path, json.dumps(config).encode())
        if args.action != 'set-name':
            print('Pairing key (store in your password manager):', key)
