const invite = new URLSearchParams(location.hash.slice(1)).get('invite');
history.replaceState(null, '', location.pathname + location.search);

const choices = document.getElementById('pairChoices');
const browser = document.getElementById('pairBrowser');
const app = document.getElementById('pairApp');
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

browser.onclick = async () => {
  browser.disabled = true;
  app.setAttribute('aria-disabled', 'true');
  status.textContent = 'Pairing…';
  try {
    const response = await fetch('/api/redeem', {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({invite})
    });
    if (!response.ok) {
      const result = await response.json();
      status.textContent = result.error;
      if (response.status === 401) {
        choices.hidden = true;
        app.removeAttribute('href');
      }
      return;
    }
    location.replace('/');
  } catch {
    status.textContent = 'Could not reach LaserNotes. Check your connection and try again.';
  } finally {
    browser.disabled = false;
    app.removeAttribute('aria-disabled');
  }
};
