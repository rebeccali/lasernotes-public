const invite = new URLSearchParams(location.hash.slice(1)).get('invite');
history.replaceState(null, '', location.pathname + location.search);

const choices = document.getElementById('pairChoices');
const browser = document.getElementById('pairBrowser');
const app = document.getElementById('pairApp');
const older = document.getElementById('pairOlder');
const keyPanel = document.getElementById('olderApp');
const address = document.getElementById('olderAddress');
const key = document.getElementById('olderKey');
const copyStatus = document.getElementById('olderCopyStatus');
const status = document.getElementById('pairStatus');

if (/^[A-Za-z0-9_-]{43}$/.test(invite ?? '')) {
  const query = new URLSearchParams({origin: location.origin, invite});
  app.href = 'lasernotes://pair?' + query;
  choices.hidden = false;
} else {
  status.textContent = 'Open the full invite link or ask the owner for a new one.';
}

app.addEventListener('click', event => {
  if (browser.disabled) event.preventDefault();
});

async function redeem(session) {
  browser.disabled = older.disabled = true;
  app.setAttribute('aria-disabled', 'true');
  status.textContent = 'Pairing…';
  try {
    const response = await fetch('/api/redeem', {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({invite, session})
    });
    const result = await response.json();
    if (!response.ok) {
      status.textContent = result.error;
      if (response.status === 401) {
        choices.hidden = true;
        app.removeAttribute('href');
      }
      return;
    }
    choices.hidden = true;
    app.removeAttribute('href');
    if (session) {
      location.replace('/');
    } else {
      status.textContent = '';
      address.value = result.origin;
      key.value = result.key;
      keyPanel.hidden = false;
      document.getElementById('olderAppTitle').focus();
    }
  } catch {
    status.textContent = 'Could not reach LaserNotes. Check your connection and try again.';
  } finally {
    browser.disabled = older.disabled = false;
    app.removeAttribute('aria-disabled');
  }
}

browser.onclick = () => redeem(true);
older.onclick = () => redeem(false);

async function copy(field, label) {
  try {
    await navigator.clipboard.writeText(field.value);
    copyStatus.textContent = label + ' copied.';
  } catch {
    field.select();
    copyStatus.textContent = 'Copy the selected text.';
  }
}

document.getElementById('copyAddress').onclick = () => copy(address, 'Server address');
document.getElementById('copyOlderKey').onclick = () => copy(key, 'Device key');
window.addEventListener('pagehide', () => {
  if (keyPanel.hidden) return;
  address.value = key.value = '';
  copyStatus.textContent = '';
  keyPanel.hidden = true;
  status.textContent = 'This invite was used. Ask the owner for a new link if you still need to connect.';
});
