const $ = id => document.getElementById(id);
const editor = $('editUser'), inviteDialog = $('inviteDialog');
let busy = false, customId = false;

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
      + ' All existing keys and invite links will stop working immediately.';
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
  const invite = document.createElement('button');
  invite.textContent = 'Invite link';
  invite.setAttribute('aria-label', 'Invite link for @' + person.id);
  invite.onclick = () => update({action: 'create-invite', user: person.id});
  row.append(invite);
  for (const rename of [true, false]) {
    const button = document.createElement('button');
    button.textContent = rename ? 'Rename' : 'Regenerate key';
    button.setAttribute('aria-label', button.textContent + ' for @' + person.id);
    button.onclick = () => edit(person, rename);
    row.append(button);
  }
  return row;
}

function showInvite(user, {invite, origin}) {
  const link = origin + '/pair#invite=' + invite;
  const code = window.qrcode(0, 'M');
  code.addData(link);
  code.make();
  const canvas = $('inviteQr');
  const size = code.getModuleCount(), pixel = 4, border = 4;
  canvas.width = canvas.height = (size + 2 * border) * pixel;
  const drawing = canvas.getContext('2d');
  drawing.fillStyle = '#fff';
  drawing.fillRect(0, 0, canvas.width, canvas.height);
  drawing.fillStyle = '#000';
  for (let row = 0; row < size; row++) {
    for (let col = 0; col < size; col++) {
      if (code.isDark(row, col)) drawing.fillRect((col + border) * pixel, (row + border) * pixel, pixel, pixel);
    }
  }
  $('inviteTitle').textContent = 'Invite link for @' + user;
  $('inviteLink').value = link;
  $('inviteStatus').textContent = '';
  $('shareInvite').hidden = !navigator.share;
  inviteDialog.showModal();
}

function signBackIn(key) {
  const dialog = $('ownerRotated'), button = $('signBackIn');
  dialog.oncancel = event => event.preventDefault();
  button.onclick = async () => {
    button.disabled = true;
    try {
      const response = await fetch('/api/login', {
        method: 'POST', headers: {Authorization: 'Bearer ' + key, 'Content-Type': 'application/json'},
        body: '{}'
      });
      if (!response.ok) throw new Error();
      location.reload();
    } catch {
      $('signBackInStatus').textContent = 'Could not sign back in. Try again here.';
      button.disabled = false;
    }
  };
  dialog.showModal();
}

async function update(change) {
  if (busy) return;
  busy = true;
  const message = editor.open ? $('editError') : $('adminStatus');
  message.textContent = change?.action === 'create-invite' ? 'Creating invite…' : change ? 'Saving…' : 'Loading users…';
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
    if (result.invite) showInvite(change.user, result);
    if (change?.action === 'add-user') $('adminStatus').textContent = 'User created. Select Invite link to send an invitation.';
    if (change?.action === 'rotate-key') {
      if (change.user === 'owner') signBackIn(result.key);
      else $('adminStatus').textContent = 'Devices signed out. Select Invite link to pair again.';
    }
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
$('copyInvite').onclick = async () => {
  try {
    await navigator.clipboard.writeText($('inviteLink').value);
    $('inviteStatus').textContent = 'Link copied.';
  } catch {
    $('inviteLink').select();
    $('inviteStatus').textContent = 'Copy the selected link.';
  }
};
$('shareInvite').onclick = async () => {
  try {
    await navigator.share({title: 'LaserNotes invite', url: $('inviteLink').value});
  } catch (error) {
    if (error.name !== 'AbortError') $('inviteStatus').textContent = 'Could not share the link. Try copying it.';
  }
};
$('closeInvite').onclick = () => inviteDialog.close();
function clearInvite() {
  $('inviteLink').value = '';
  $('inviteQr').width = 0;
}
inviteDialog.onclose = clearInvite;
window.addEventListener('pagehide', () => {
  clearInvite();
  $('signBackIn').onclick = null;
  $('userList').replaceChildren();
});
window.addEventListener('pageshow', event => {
  if (event.persisted) location.reload();
});
update();
