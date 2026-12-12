"""Account configuration shared by the command line and owner web interface."""
import fcntl
import hashlib
import hmac
import json
from pathlib import Path
import re
import secrets
from urllib.parse import urlsplit

OWNER = 'owner'


class AccountError(ValueError):
    pass


def accounts(config):
    # Old installations keep the original paths, key hash and deterministic note IDs.
    primary = dict(vault=config['vault'], key_hash=config['key_hash'],
                   name=config.get('name', 'Owner'))
    return {OWNER: primary, **config.get('users', {})}


def new_vault(data, user, vault, users):
    if vault:
        if not vault.is_dir():
            raise AccountError('Vault directory unavailable')
        folder = vault.resolve() / 'LaserNotes'
    else:
        folder = data / 'users' / user / 'vault'
    if folder.is_symlink() or folder.resolve() != folder:
        raise AccountError('Choose a real vault folder')
    for item in users.values():
        other = Path(item['vault']).resolve()
        if folder == other or folder in other.parents or other in folder.parents:
            raise AccountError('Each user needs a separate vault')
    if user != OWNER and folder.exists() and any(folder.iterdir()):
        raise AccountError('New users need an empty LaserNotes folder')
    folder.mkdir(parents=True, exist_ok=True)
    return str(folder)


def change_account(data, atomic, action, user, name=None, *, vault=None, origin=None, owner_hash=None):
    """Read, validate and persist a single change. Never persist the raw key."""
    path = data / 'config.json'
    with (data / 'config.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if action == 'setup':
            if path.exists() or user != OWNER or not vault or not origin:
                raise AccountError('Setup creates the initial owner only')
            config = dict(origin=origin)
            target = config
            users = {}
        else:
            config = json.loads(path.read_text())
            if owner_hash is not None and not hmac.compare_digest(config['key_hash'], owner_hash):
                raise AccountError('The owner key changed on disk. Restart the server and pair again.')
            users = accounts(config)
            if action == 'add-user':
                if not re.fullmatch('[a-z][a-z0-9_-]{0,31}', user):
                    raise AccountError('Start the user ID with a lowercase letter. Use up to 32 letters, digits, underscores or hyphens.')
                if user in users:
                    raise AccountError('That user ID already exists.')
                target = {}
                config.setdefault('users', {})[user] = target
            elif action in ('set-name', 'rotate-key'):
                if user not in users:
                    raise AccountError('Unknown user')
                target = config if user == OWNER else config['users'][user]
            else:
                raise AccountError('Unknown account action')

        if action == 'set-name' and name is None:
            raise AccountError('Provide a display name')
        if name is None:
            name = target.get('name', 'Owner' if user == OWNER else user)
        name = name.strip()
        if not name or not name.isprintable() or len(name) > 64 or any(
                uid != user and item['name'].casefold() == name.casefold() for uid, item in users.items()):
            raise AccountError('Choose a unique display name of 1 to 64 characters')
        target['name'] = name

        if action in ('setup', 'add-user'):
            target['vault'] = new_vault(data, user, vault, users)
        key = None
        if action != 'set-name':
            key = secrets.token_urlsafe(32)
            target['key_hash'] = hashlib.sha256(key.encode()).hexdigest()
        atomic(path, json.dumps(config).encode())
        return config, key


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
    if args.action == 'serve':
        return json.loads(path.read_text())
    try:
        _, key = change_account(data, atomic, args.action, args.user, args.name,
                                vault=args.vault, origin=args.origin)
    except AccountError as error:
        parser.error(str(error))
    if key:
        print('Pairing key (store in your password manager):', key)
