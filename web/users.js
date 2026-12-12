const $ = id => document.getElementById(id);
const editor = $('editUser'), keyDialog = $('keyDialog');
let busy = false, customId = false, rePair = false;

$('displayName').oninput = () => {
  if (!customId) {
    $('userId').value = $('displayName').value.normalize('NFKD').toLowerCase()
      .replace(/\p{Mark}/gu, '').replace(/^[^a-z]+/, '').replace(/[^a-z0-9_]+/g, '-')
      .slice(0, 32).replace(/-$/, '');
  }
};
$('userId').oninput = () => { customId = !!$('userId').value; };

function edit(person, rename) {
  const self = person.id === 'owner';
  $('editTitle').textContent = rename ? 'Rename @' + person.id : 'Regenerate pairing key?';
  $('editInfo').textContent = rename ? 'Everyone will see the new name. The user ID stays the same.'
    : (self ? 'You’ll be signed out here and on your other devices.'
            : person.name + ' (@' + person.id + ') will be signed out on all devices.')
      + ' The old key will stop working immediately. Notes and sharing will stay the same.';
  $('renameField').hidden = $('newName').disabled = !rename;
  $('newName').value = person.name;
  $('confirm').textContent = rename ? 'Save name' : 'Regenerate key';
  $('editError').textContent = '';
  $('changeUser').onsubmit = event => {
    event.preventDefault();
    update(rename ? {action: 'set-name', user: person.id, name: $('newName').value.trim()}
                  : {action: 'rotate-key', user: person.id});
  };
  editor.showModal();
  if (rename) $('newName').select();
}

function userRow(person) {
  const row = document.createElement('li');
  const identity = document.createElement('div');
  const name = document.createElement('strong');
  name.textContent = person.name;
  const id = document.createElement('small');
  id.textContent = '@' + person.id + (person.id === 'owner' ? ' · You' : '');
  identity.append(name, id);
  row.append(identity);
  for (const rename of [true, false]) {
    const button = document.createElement('button');
    button.textContent = rename ? 'Rename' : 'Regenerate key';
    button.setAttribute('aria-label', button.textContent + ' for @' + person.id);
    button.onclick = () => edit(person, rename);
    row.append(button);
  }
  return row;
}

function showKey(user, key) {
  rePair = user === 'owner';
  $('keyTitle').textContent = 'Pairing key for @' + user;
  $('keyInfo').textContent = rePair
    ? 'Save your new key before closing. You’ll need it to sign back in.'
    : 'Send the address and key privately to this person so they can connect.';
  $('address').value = location.origin;
  $('pairingKey').value = key;
  $('copyStatus').textContent = '';
  keyDialog.showModal();
}

async function update(change) {
  if (busy) return;
  busy = true;
  const message = editor.open ? $('editError') : $('adminStatus');
  message.textContent = change ? 'Saving…' : 'Loading users…';
  const buttons = document.querySelectorAll('#userAdmin button');
  buttons.forEach(button => { button.disabled = true; });
  try {
    const headers = {'X-Laser-User': 'owner'};
    const response = await fetch('/api/users', change ? {
      method: 'POST', headers: {...headers, 'Content-Type': 'application/json'},
      body: JSON.stringify(change)
    } : {headers});
    if ([401, 403].includes(response.status)) {
      location.replace('/');
      return;
    }
    const result = await response.json();
    if (!response.ok) throw new Error(result.error);
    editor.close();
    $('userList').replaceChildren(...result.users.map(userRow));
    $('adminStatus').textContent = change?.action === 'set-name' ? 'Display name updated.' : '';
    if (change?.action === 'add-user') {
      $('createUser').reset();
      customId = false;
    }
    if (result.key) showKey(change.user, result.key);
  } catch (error) {
    message.textContent = error.message;
  } finally {
    buttons.forEach(button => { button.disabled = false; });
    busy = false;
  }
}

$('createUser').onsubmit = event => {
  event.preventDefault();
  update({action: 'add-user', user: $('userId').value, name: $('displayName').value.trim()});
};
$('cancel').onclick = () => editor.close();
editor.oncancel = event => { if (busy) event.preventDefault(); };
$('copyKey').onclick = async () => {
  try {
    await navigator.clipboard.writeText($('pairingKey').value);
    $('copyStatus').textContent = 'Key copied.';
  } catch {
    $('pairingKey').select();
    $('copyStatus').textContent = 'Copy the selected key manually.';
  }
};
$('done').onclick = () => keyDialog.close();
keyDialog.oncancel = event => {
  if (rePair) {
    event.preventDefault();
    $('copyStatus').textContent = 'Save the key, then select “I saved it” to sign back in.';
  }
};
keyDialog.onclose = () => {
  $('pairingKey').value = '';
  if (rePair) location.replace('/');
};
window.addEventListener('pagehide', () => {
  $('pairingKey').value = '';
  $('userList').replaceChildren();
});
window.addEventListener('pageshow', event => {
  if (event.persisted) location.reload();
});
update();
