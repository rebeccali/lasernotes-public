import {saveNote} from './save.mjs';

const $ = id => document.getElementById(id);
const colors = ['paper', 'sage', 'apricot', 'sky', 'lilac', 'rose', 'butter'];
let directory = null;
let notes = [], view = 'active', editing = null, saving = false;
const el = (name, value) =>
    Object.assign(document.createElement(name), {textContent: value ?? ''});
const status = text => {
  ($('editor').open ? $('editMsg') : $('msg')).textContent = text;
};
async function api(path, data, headers = {}) {
  if (directory) headers['X-Laser-User'] = directory.me;
  const res = await fetch('/api/' + path, data === undefined ? {headers} : {
    method: 'POST',
    headers: {'Content-Type': 'application/json', ...headers},
    body: JSON.stringify(data)
  });
  const result = await res.json();
  if (!res.ok)
    throw Object.assign(new Error(result.error), {status: res.status});
  return result;
}
function screen(paired) {
  if (!paired) {
    sizes.disconnect();
    directory = null;
    notes = [];
    $('cards').replaceChildren();
    $('accountTools').open = false;
    $('accountTools').querySelectorAll('.install-help').forEach(help => { help.open = false; });
    $('initial').textContent = $('accountName').textContent = '';
  }
  $('pair').hidden = paired;
  $('home').hidden = $('notebookTools').hidden = $('accountTools').hidden = !paired;
}
async function refresh(background = false) {
  try {
    const account = await api('users');
    directory = account;
    const latest = await api('notes');
    if (directory !== account) return;
    const changed = !background || notes.length !== latest.length || latest.some((n, i) => {
      const old = notes[i];
      return n.id !== old.id || n.rev !== old.rev || n.cover !== old.cover ||
        n.updated !== old.updated || n.ownerName !== old.ownerName ||
        n.mine !== old.mine || n.sharedWith.join() !== old.sharedWith.join();
    });
    if (!editing) notes = latest;
    $('accountName').textContent = account.users.find(person => person.id === account.me).name;
    $('initial').textContent = Array.from($('accountName').textContent)[0]?.toUpperCase() || '';
    $('manageUsers').hidden = $('checkUpdates').hidden = account.me !== 'owner';
    screen(true);
    if (!editing && changed) draw();
  } catch (e) {
    if (e.status === 401)
      screen(false);
    else
      status(e.message);
  }
}
$('login').onsubmit = async e => {
  e.preventDefault();
  try {
    await api('login', {}, {Authorization: 'Bearer ' + $('key').value.trim()});
    $('key').value = '';
    status('');
    await refresh();
  } catch (e) {
    status(e.message);
  }
};
const accountTools = $('accountTools');
function closeAccountTools(event) {
  if (accountTools.open && !accountTools.contains(event.target)) accountTools.open = false;
}
document.addEventListener('click', closeAccountTools);
document.addEventListener('focusin', closeAccountTools);
accountTools.addEventListener('keydown', event => {
  if (event.key === 'Escape' && accountTools.open) {
    accountTools.open = false;
    accountTools.querySelector('summary').focus();
  }
});
accountTools.querySelector('.account-actions').onclick = event => {
  if (event.target.closest('button, a[download]')) accountTools.open = false;
};
$('manageUsers').onclick = () => {
  if (!editing || dismiss()) location.assign('/users');
};
$('checkUpdates').onclick = async () => {
  const button = $('checkUpdates');
  const message = $('updateStatus');
  button.disabled = true;
  message.hidden = false;
  message.textContent = 'Starting update check…';
  try {
    await api('check-updates', {});
    message.textContent = 'Update check started. If a new version is deployed, the site will restart and ask you to pair again.';
  } catch (e) {
    message.textContent = e.message;
  } finally {
    button.disabled = false;
  }
};
$('logout').onclick = async () => {
  if (editing && !dismiss()) return;
  try {
    await api('logout', {});
    notes = [];
    draw();
    screen(false);
    $('updateStatus').hidden = true;
  } catch (e) {
    status(e.message);
  }
};
const linkPattern = /\[([^\]\n]+)\]\((https?:\/\/[^\s)]+)\)|(https?:\/\/[^\s<>()]+)/gi;
function appendLinks(p, text) {
  let end = 0;
  for (const m of text.matchAll(linkPattern)) {
    p.append(text.slice(end, m.index));
    const a = el('a', m[1] || m[3]);
    a.setAttribute('href', m[2] || m[3]);
    if (m[1]) a.dataset.named = '';
    a.target = '_blank';
    a.rel = 'noopener noreferrer';
    p.append(a);
    end = m.index + m[0].length;
  }
  p.append(text.slice(end));
}
function caretAtClick(event) {
  if (document.caretPositionFromPoint) {
    const pos = document.caretPositionFromPoint(event.clientX, event.clientY);
    return pos && {node: pos.offsetNode, offset: pos.offset};
  }
  const range = document.caretRangeFromPoint?.(event.clientX, event.clientY);
  return range && {node: range.startContainer, offset: range.startOffset};
}
// Keep DOM and keyboard order in sync with the pinned-first date order.
// Each card occupies enough 4px grid tracks for its own content and gutter.
const sizes = new ResizeObserver(entries => {
  for (const {target, borderBoxSize} of entries) {
    const height = borderBoxSize?.[0]?.blockSize ?? target.offsetHeight;
    target.style.gridRowEnd = 'span ' + Math.ceil((height + 18) / 4);
  }
});
function setLayout(mode) {
  $('cards').classList.toggle('list', mode === 'list');
  for (const id of ['grid', 'list']) $(id).setAttribute('aria-pressed', id === mode);
}
for (const mode of ['grid', 'list']) {
  $(mode).onclick = () => {
    setLayout(mode);
    try { localStorage.setItem('noteLayout', mode); } catch {}
  };
}
try { if (localStorage.getItem('noteLayout') === 'list') setLayout('list'); } catch {}

const dateFormat = new Intl.DateTimeFormat(undefined, {month: 'short', day: 'numeric'});
function noteFooter(note, lines) {
  const footer = el('footer');
  const date = new Date(note.updated);
  const time = el('time', date.getFullYear() === new Date().getFullYear()
    ? dateFormat.format(date) : date.toLocaleDateString());
  time.dateTime = date.toISOString();
  time.title = 'Edited ' + date.toLocaleString();
  footer.append(time);
  if (!note.mine || note.sharedWith.length) {
    footer.append(el('span', note.mine ? 'Shared' : 'Shared by ' + note.ownerName));
  }
  const tasks = lines.map(line => listMarker.exec(line)?.[3]).filter(marker => marker !== undefined);
  if (tasks.length) {
    const done = tasks.filter(marker => marker !== ' ').length;
    const progress = el('span', done + ' / ' + tasks.length);
    const meter = el('progress');
    meter.max = tasks.length;
    meter.value = done;
    meter.setAttribute('aria-label', 'Completed tasks');
    progress.prepend(meter);
    footer.append(progress);
  }
  return footer;
}
let displayedSearch = '';
function draw() {
  const cards = $('cards');
  sizes.disconnect();
  cards.replaceChildren();
  document.querySelectorAll('nav button')
      .forEach(
          b =>
              b.setAttribute('aria-pressed', String(b.dataset.state === view)));
  displayedSearch = $('search').value;
  const search = displayedSearch.trim().toLowerCase();
  const matches =
      notes
          .filter(
              n => n.state === view &&
                  (n.title + ' ' + n.body).toLowerCase().includes(search))
          .sort((a, b) => b.pinned - a.pinned || b.updated - a.updated);
  $('viewName').textContent = {active: 'All notes', archived: 'Archive', trash: 'Trash'}[view];
  $('noteCount').textContent = matches.length;
  if (!matches.length)
    cards.append(Object.assign(
        el('p',
           search                ? 'No matching notes.' :
               view === 'active' ? 'Your notes will appear here.' :
                                   'Nothing here yet.'),
        {className: 'empty'}));
  for (const n of matches) {
    const card = el('article');
    card.className = 'card ' + (colors.includes(n.color) ? n.color : 'paper');
    if (n.cover) card.append(coverImage(photoUrl(n), true));
    const h = el('h3'), open = el('button', n.title || 'Untitled');
    open.onclick = e => {
      const point = e.detail && caretAtClick(e);
      const offset = point && open.contains(point.node) ? point.offset : 0;
      if (edit(n)) $('title').setSelectionRange(offset, offset);
    };
    h.append(open);
    if (n.pinned) h.append($('pin').content.cloneNode(true));
    card.append(h);
    const lines = n.body.split('\n');
    const preview = el('div');
    preview.className = 'preview';
    let remaining = 420;
    for (const [i, line] of lines.entries()) {
      if (i >= 12 || remaining <= 0) break;
      const snippet = line.length > remaining
        ? line.slice(0, remaining).replace(/\s+\S{0,24}$/, '').trimEnd() + '…' : line;
      const p = makeRow(snippet);
      if (line.length > remaining) {
        // A cut-off URL must never become a link to a different destination.
        for (const link of p.querySelectorAll('a')) link.replaceWith(link.textContent);
      }
      remaining -= line.length;
      const box = p.querySelector('input');
      if (box) box.onchange = async () => {
        box.disabled = true;
        const lines = n.body.split('\n');
        lines[i] = line.replace(/\[[ xX]\]/, box.checked ? '[x]' : '[ ]');
        try {
          await saveNote(api, n, {...n, body: lines.join('\n')});
        } catch (e) {
          status(e.message);
        }
        await refresh();
      };
      p.onclick = event => {
        if (event.target.closest('input, a')) return;
        const point = caretAtClick(event);
        let offset = 0;
        if (point && p.contains(point.node)) {
          const range = document.createRange();
          range.selectNodeContents(p);
          range.setEnd(point.node, point.offset);
          offset = range.toString().length;
        }
        if (!edit(n)) return;
        const row = body.children[i];
        const walker = document.createTreeWalker(row, NodeFilter.SHOW_TEXT);
        let node;
        while ((node = walker.nextNode())) {
          if (node.parentElement.closest('.row-controls')) continue;
          if (offset <= node.length) break;
          offset -= node.length;
        }
        placeCaret(node || row, node ? Math.max(0, offset) : row.childNodes.length);
      };
      preview.append(p);
    }
    card.append(preview);
    if (preview.childElementCount < lines.length || remaining < 0) {
      const more = el('button', 'Read more');
      more.className = 'more';
      card.append(more);
    }
    card.append(noteFooter(n, lines));
    card.onclick = event => {
      if (event.target.closest('.note-row, h3 button')) return;
      if (edit(n) && !event.target.closest('.more, .cover')) {
        const row = body.lastElementChild;
        placeCaret(row, row.childNodes.length);
      }
    };
    cards.append(card);
    sizes.observe(card);
  }
}
document.querySelectorAll('nav button').forEach(b => b.onclick = () => {
  if (editing && !dismiss()) return;
  view = b.dataset.state;
  draw();
});
$('search').oninput = () => {
  if (!editing || dismiss()) draw();
  else $('search').value = displayedSearch;
};
function pickColor(color) {
  $('color').value=color;
  if ($('editor').open) $('editor').className = 'card ' + color;
  for(const chip of $('swatches').children)chip.setAttribute('aria-pressed',String(chip.dataset.color===color));
}
for(const color of colors){
  const chip=el('button');chip.type='button';chip.className=color;chip.dataset.color=color;
  chip.title=color;chip.setAttribute('aria-label',color);chip.onclick=()=>pickColor(color);$('swatches').append(chip);
}
$('title').oninput = () => {
  const title = $('title');
  if (/[\r\n]/.test(title.value)) title.value = title.value.replace(/[\r\n]+/g, ' ');
};
$('title').onkeydown = e => {
  if (e.key === 'Enter' && !e.isComposing) {
    e.preventDefault();
    placeCaret(body.firstElementChild, rowStart(body.firstElementChild));
  }
};
const body = $('body');
const listMarker = /^([ \t]*)([-*] (?:\[([ xX])\](?: |$))?)/;
let lastRange = null;
let history = [], historyIndex = 0, lastTyping = 0;

function rowControls(row, prefix) {
  row.querySelector(':scope > .row-controls')?.remove();
  row.dataset.prefix = prefix;
  const match = listMarker.exec(prefix);
  row.toggleAttribute('data-list', Boolean(match));
  row.dataset.depth = match ? Math.min(6, Math.floor(match[1].length / 2)) : 0;
  if (!match) return;

  const controls = el('span');
  controls.className = 'row-controls';
  controls.contentEditable = 'false';
  const grip = el('button');
  grip.type = 'button';
  grip.className = 'grip';
  grip.setAttribute('aria-label', 'Indent or outdent row');
  grip.title = 'Drag sideways, or press an arrow key';
  controls.append(grip);

  let downX;
  grip.onpointerdown = e => {
    downX = e.clientX;
    grip.setPointerCapture(e.pointerId);
  };
  grip.onpointerup = e => {
    const delta = e.clientX - downX;
    if (Math.abs(delta) >= 16)
      indentRow(row, Math.sign(delta) * Math.max(1, Math.round(Math.abs(delta) / 32)), true);
  };
  grip.onkeydown = e => {
    if (!['ArrowLeft', 'ArrowRight', 'Enter', ' '].includes(e.key)) return;
    e.preventDefault();
    indentRow(row, e.key === 'ArrowLeft' ? -1 : 1, true);
  };

  if (match[3] === undefined) {
    controls.dataset.bullet = '';
  } else {
    const box = el('input');
    box.type = 'checkbox';
    box.checked = match[3] !== ' ';
    box.setAttribute('aria-label', row.textContent.trim() || 'Task');
    box.onchange = () => {
      row.dataset.prefix = row.dataset.prefix.replace(/\[[ xX]\]/, box.checked ? '[x]' : '[ ]');
      updateBody();
    };
    controls.append(box);
  }
  row.prepend(controls);
}

function makeRow(line) {
  const row = el('div');
  row.className = 'note-row';
  const prefix = listMarker.exec(line)?.[0] || '';
  const content = line.slice(prefix.length);
  if (content) appendLinks(row, content);
  else row.append(el('br'));
  rowControls(row, prefix);
  return row;
}

function rowText(node) {
  if (node.nodeType === Node.TEXT_NODE) return node.data;
  if (node.matches?.('.row-controls, br')) return '';
  const text = Array.from(node.childNodes, rowText).join('');
  if (node.matches?.('a[data-named]') && text)
    return '[' + text + '](' + node.getAttribute('href') + ')';
  return text;
}

function rowSource(row, content) {
  const prefix = row.dataset.prefix || '';
  return prefix + (content && prefix.endsWith(']') ? ' ' : '') + content;
}

function bodyText() {
  return Array.from(body.children, row => rowSource(row, rowText(row))).join('\n');
}

function setBody(text) {
  const rows = document.createDocumentFragment();
  for (const line of text.split('\n')) rows.append(makeRow(line));
  body.replaceChildren(rows);
  lastRange = null;
}

function isCheckedRow(row) {
  const mark = listMarker.exec(row.dataset.prefix || '')?.[3];
  return mark === 'x' || mark === 'X';
}

$('clearChecked').onclick = () => {
  const uncheckedRows = Array.from(body.children).filter(row => !isCheckedRow(row));
  setBody(uncheckedRows.map(row => rowSource(row, rowText(row))).join('\n'));
  updateBody();
  const row = body.firstElementChild;
  placeCaret(row, rowStart(row));
};

function updateBody(typing = false) {
  const text = bodyText();
  body.toggleAttribute('data-empty', !text);
  $('clearChecked').disabled = !Array.from(body.children).some(isCheckedRow);
  if (!$('scaler').hidden) displayScale();
  if (text === history[historyIndex]) return;
  const now = performance.now();
  if (typing && lastTyping && now - lastTyping < 600) {
    history[historyIndex] = text;
  } else {
    history.splice(historyIndex + 1, history.length, text);
    if (history.length > 50) history.shift();
    historyIndex = history.length - 1;
  }
  lastTyping = typing ? now : 0;
}

function restoreHistory(steps) {
  const next = historyIndex + steps;
  if (next < 0 || next >= history.length) return;
  const range = editorRange();
  const row = range && rowAt(range.startContainer, range.startOffset);
  const index = row ? Array.prototype.indexOf.call(body.children, row) : 0;
  historyIndex = next;
  lastTyping = 0;
  setBody(history[next]);
  const target = body.children[Math.min(index, body.children.length - 1)];
  placeCaret(target, target.childNodes.length - Number(target.lastChild?.nodeName === 'BR'));
  updateBody();
}

function editorRange() {
  const selection = getSelection();
  if (selection.rangeCount && body.contains(selection.getRangeAt(0).commonAncestorContainer))
    return selection.getRangeAt(0);
  return lastRange?.startContainer.isConnected && body.contains(lastRange.startContainer) ? lastRange : null;
}

function rowAt(node, offset, end = false) {
  if (node === body)
    return body.children[Math.min(body.children.length - 1, Math.max(0, offset - Number(end)))];
  return (node.nodeType === Node.ELEMENT_NODE ? node : node.parentElement).closest('.note-row');
}

function rowStart(row) {
  return Number(row.firstChild?.classList?.contains('row-controls') || false);
}

function placeCaret(node, offset) {
  body.focus();
  getSelection().collapse(node, offset);
}

function lineSlice(row, node, offset, before) {
  if (node === body) return before ? '' : rowText(row);
  const range = document.createRange();
  range.selectNodeContents(row);
  if (before) range.setEnd(node, offset);
  else range.setStart(node, offset);
  return rowText(range.cloneContents());
}

function replaceSelection(parts, enter = false) {
  const range = editorRange();
  if (!range) return;
  const first = rowAt(range.startContainer, range.startOffset);
  const last = rowAt(range.endContainer, range.endOffset, !range.collapsed);
  if (!first || !last) return;
  const head = lineSlice(first, range.startContainer, range.startOffset, true);
  const tail = range.endContainer === body && !range.collapsed ? '' :
      lineSlice(last, range.endContainer, range.endOffset, false);
  const prefix = first.dataset.prefix;
  if (enter && range.collapsed && prefix && !head && !tail) {
    rowControls(first, '');
    placeCaret(first, 0);
    updateBody();
    return;
  }
  const continuation = enter ? prefix.replace(/\[[xX]\]/, '[ ]').replace(/\]$/, '] ') : '';
  const lines = parts.slice();
  lines[0] = range.startContainer === body && !range.collapsed ? lines[0] :
      rowSource(first, head + lines[0]);
  if (lines.length > 1) lines[lines.length - 1] = continuation + lines.at(-1);
  const rows = lines.map(makeRow);
  const target = rows.at(-1);
  const caret = target.childNodes.length - Number(target.lastChild?.nodeName === 'BR');
  if (tail) {
    target.querySelector(':scope > br')?.remove();
    if (target.dataset.prefix.endsWith(']')) target.dataset.prefix += ' ';
    appendLinks(target, tail);
  }
  const stop = last.nextSibling;
  for (let row = first; row !== stop;) {
    const next = row.nextSibling;
    row.remove();
    row = next;
  }
  for (const row of rows) body.insertBefore(row, stop);
  placeCaret(target, Math.max(rowStart(target), caret));
  updateBody();
}

function indentRow(row, steps, focusGrip = false) {
  const prefix = row.dataset.prefix;
  if (!prefix) return;
  const spaces = prefix.match(/^ */)[0];
  const next = Math.max(0, steps > 0 && focusGrip ?
      Math.max(spaces.length, Math.min(12, spaces.length + steps * 2)) : spaces.length + steps * 2);
  rowControls(row, ' '.repeat(next) + prefix.slice(spaces.length));
  if (focusGrip) {
    row.querySelector('.grip').focus();
    updateBody();
  }
}

function formatTypedRow() {
  const range = editorRange();
  if (!range?.collapsed) return;
  const row = rowAt(range.startContainer, range.startOffset);
  if (!row) return;
  const box = row.querySelector('input[type="checkbox"]');
  if (box) box.setAttribute('aria-label', row.textContent.trim() || 'Task');
  const text = rowText(row);
  if (row.dataset.prefix && !/^\[[ xX]\](?: |$)/.test(text)) return;
  const line = rowSource(row, text);
  if ((listMarker.exec(line)?.[0] || '') === row.dataset.prefix) return;
  const replacement = makeRow(line);
  row.replaceWith(replacement);
  placeCaret(replacement, rowStart(replacement));
}

document.addEventListener('selectionchange', () => {
  const selection = getSelection();
  if (selection.rangeCount && body.contains(selection.getRangeAt(0).commonAncestorContainer))
    lastRange = selection.getRangeAt(0).cloneRange();
});

body.addEventListener('beforeinput', e => {
  if (e.isComposing) return;
  if (e.inputType.startsWith('format')) {
    e.preventDefault();
    return;
  }
  if (e.inputType === 'historyUndo' || e.inputType === 'historyRedo') {
    e.preventDefault();
    restoreHistory(e.inputType === 'historyUndo' ? -1 : 1);
    return;
  }
  const range = editorRange();
  if (!range) return;
  const first = rowAt(range.startContainer, range.startOffset);
  const last = rowAt(range.endContainer, range.endOffset, !range.collapsed);
  if (e.inputType === 'insertText' && e.data === ' ' && range.collapsed &&
      first?.dataset.prefix.endsWith(']') && !rowText(first)) {
    e.preventDefault();
    first.dataset.prefix += ' ';
    updateBody(true);
  } else if (e.inputType === 'insertParagraph' || e.inputType === 'insertLineBreak') {
    e.preventDefault();
    replaceSelection(['', ''], e.inputType === 'insertParagraph');
  } else if (!range.collapsed && (first !== last || range.startContainer === body ||
      range.endContainer === body) && /^(insertText|delete)/.test(e.inputType)) {
    e.preventDefault();
    replaceSelection([e.data || '']);
  } else if (range.collapsed && first && /^deleteContent(Backward|Forward)$/.test(e.inputType)) {
    const backwards = e.inputType === 'deleteContentBackward';
    const adjacent = backwards ? first.previousElementSibling : first.nextElementSibling;
    if (lineSlice(first, range.startContainer, range.startOffset, backwards)) return;
    if (backwards && first.dataset.prefix) {
      e.preventDefault();
      rowControls(first, '');
      placeCaret(first, 0);
      updateBody();
    } else if (adjacent) {
      e.preventDefault();
      const join = document.createRange();
      if (backwards) {
        join.setStart(adjacent, adjacent.childNodes.length);
        join.setEnd(first, rowStart(first));
      } else {
        join.setStart(first, first.childNodes.length);
        join.setEnd(adjacent, rowStart(adjacent));
      }
      getSelection().removeAllRanges();
      getSelection().addRange(join);
      replaceSelection(['']);
    }
  }
});

body.addEventListener('input', e => {
  if (!e.isComposing) formatTypedRow();
  if (!e.isComposing) updateBody(e.inputType === 'insertText');
});
body.addEventListener('compositionend', () => {
  formatTypedRow();
  updateBody();
});
body.addEventListener('paste', e => {
  e.preventDefault();
  replaceSelection(e.clipboardData.getData('text/plain').split(/\r\n?|\n/));
});
body.addEventListener('drop', e => e.preventDefault());
body.addEventListener('keydown', e => {
  if (!(e.metaKey || e.ctrlKey) || e.altKey || e.isComposing) return;
  const key = e.key.toLowerCase();
  if (key === 'z' || key === 'y') {
    e.preventDefault();
    restoreHistory(key === 'y' || e.shiftKey ? 1 : -1);
  } else if (key === 'a' && e.target === body) {
    e.preventDefault();
    getSelection().selectAllChildren(body);
  }
});
body.addEventListener('click', e => {
  const link = e.target.closest('a');
  if (link && !e.metaKey && !e.ctrlKey) e.preventDefault();
});

function displayScale(){
  const f=Number($('factor').value),lines=bodyText().split('\n');
  $('applyScale').disabled=!Number.isFinite(f)||f<=0;
  const line=lines.find(l=>scaled(l,f)!==l);
  $('scalePreview').textContent=$('applyScale').disabled?'Enter a positive multiplier.':line?scaleLabel(line)+' → '+scaleLabel(scaled(line,f)):f===1?'Original quantities':'No leading quantities to scale.';
}
function scaleLabel(line) {
  return line.trimStart().replace(/^[-*] \[([ xX])\] /, (_, check) => check === ' ' ? '☐ ' : '☑ ')
      .replace(/^[-*] /, '• ');
}
$('factor').oninput=displayScale;
$('applyScale').onclick=()=>{const f=Number($('factor').value);if(!Number.isFinite(f)||f<=0)return;
  setBody(bodyText().split('\n').map(l=>scaled(l,f)).join('\n'));$('scaler').hidden=true;updateBody();};
let pendingPhoto, originalCover = '', previewUrl = '';
const photoTypes = ['image/png', 'image/jpeg', 'image/webp'];
function photoUrl(n) {
  return n.cover ? '/api/photos/' + n.id + '/' + n.cover : '';
}
function coverImage(url, lazy = false) {
  const img = el('img');
  img.className = 'cover';
  img.alt = 'Note cover photo';
  if (lazy) img.loading = 'lazy';
  img.src = url;
  return img;
}
function releasePreview() {
  if (previewUrl) URL.revokeObjectURL(previewUrl);
  previewUrl = '';
}
function drawCover() {
  const url = pendingPhoto === undefined ? originalCover : previewUrl;
  const photos = $('photos');
  photos.querySelector('img')?.remove();
  if (url) photos.prepend(coverImage(url));
  photos.hidden = !url;
  $('choosePhoto').textContent = url ? 'Replace photo' : 'Upload photo';
}
function selectPhoto(file) {
  if (!photoTypes.includes(file.type)) return status('Choose a JPEG, PNG or WebP image.');
  if (file.size > 6291456) return status('Choose a photo under 6 MiB.');
  releasePreview();
  pendingPhoto = file;
  previewUrl = URL.createObjectURL(file);
  drawCover();
  status('');
}
$('choosePhoto').onclick = () => $('photo').click();
$('photo').onchange = () => {
  if ($('photo').files[0]) selectPhoto($('photo').files[0]);
  $('photo').value = '';
};
$('removePhoto').onclick = () => {
  if (saving) return;
  releasePreview();
  pendingPhoto = originalCover ? null : undefined;
  drawCover();
  $('save').focus({preventScroll: true});
};
$('pastePhoto').onclick = async () => {
  const note = editing;
  try {
    if (!navigator.clipboard?.read) throw Error();
    for (const item of await navigator.clipboard.read()) {
      const type = item.types.find(type => photoTypes.includes(type));
      if (!type) continue;
      const file = await item.getType(type);
      if (editing === note && !saving) selectPhoto(file);
      return;
    }
    if (editing === note) status('Copy a photo first.');
  } catch {
    if (editing === note) status('Click the note text and press Ctrl+V or ⌘V to paste a photo.');
  }
};
$('edit').addEventListener('paste', e => {
  const image = Array.from(e.clipboardData.files).find(file => file.type.startsWith('image/'));
  if (!image) return;
  e.preventDefault();
  e.stopPropagation();
  selectPhoto(image);
}, true);
function showPeople(note) {
  $('sharing').hidden = note.mine === false || note.state !== 'active';
  const list = $('people');
  list.replaceChildren();
  if ($('sharing').hidden) return;
  for (const user of directory.users) {
    if (user.id === directory.me) continue;
    const label = el('label'), box = el('input');
    box.type = 'checkbox';
    box.value = user.id;
    box.checked = note.sharedWith?.includes(user.id) ?? false;
    box.defaultChecked = box.checked;
    label.append(box, ' ' + user.name);
    list.append(label);
  }
  if (!list.childElementCount) list.append('No other users on this server yet.');
}

function shareChanges() {
  return [...$('people').querySelectorAll('input')].filter(box => box.defaultChecked !== box.checked);
}

async function applySharing(enabled) {
  for (const box of shareChanges()) {
    if (box.checked !== enabled) continue;
    const updated = await api('shares/' + editing.id, {user: box.value, enabled});
    editing.sharedWith = updated.sharedWith;
    box.defaultChecked = enabled;
  }
}

const moveButtons = $('edit').querySelectorAll('button[data-move]');
for (const button of moveButtons) {
  button.onclick = () => saveEditor(button.dataset.move);
}

function updateMoveButtons(note) {
  for (const button of moveButtons)
    button.hidden = note.mine === false || button.dataset.move === note.state;
}

function showPinned(pinned) {
  $('pinned').setAttribute('aria-pressed', String(pinned));
  $('pinned').title = pinned ? 'Unpin note' : 'Pin note';
}

function isPinned() {
  return $('pinned').getAttribute('aria-pressed') === 'true';
}

$('pinned').onclick = () => showPinned(!isPinned());

function edit(n = {
  id: crypto.randomUUID(),
  rev: '',
  title: '',
  body: '',
  color: 'paper',
  pinned: false,
  state: 'active'
}) {
  if (editing && !dismiss()) return false;
  editing = n;
  showPeople(n);
  updateMoveButtons(n);
  $('title').value = n.title;
  pickColor(n.color);
  $('scaler').hidden = true;
  setBody(n.body);
  history = [n.body];
  historyIndex = lastTyping = 0;
  updateBody();
  showPinned(n.pinned);
  originalCover = photoUrl(n);
  pendingPhoto = undefined;
  drawCover();
  $('tools').open = false;
  $('editMsg').textContent = '';
  const editor = $('editor');
  editor.className = 'card ' + (colors.includes(n.color) ? n.color : 'paper');
  editor.showModal();
  editor.scrollTop = 0;
  $('title').focus();

  return true;
}
$('new').onclick = () => edit();
function closeEditor() {
  releasePreview();
  pendingPhoto = undefined;
  editing = null;
  const editor = $('editor');
  editor.close();
}
function dismiss() {
  if (saving) return;
  const changed = shareChanges().length || $('title').value !== editing.title ||
      $('color').value !== editing.color || bodyText() !== editing.body ||
      isPinned() !== editing.pinned || pendingPhoto !== undefined;
  if (changed && !confirm('Discard unsaved changes?')) return false;
  closeEditor();
  return true;
}
$('close').onclick = () => { if (dismiss()) draw(); };
$('editor').oncancel = e => {
  e.preventDefault();
  dismiss();
};
$('edit').onsubmit = e => {
  e.preventDefault();
  if (editing) saveEditor(editing.state);
};

async function saveEditor(state) {
  if (saving || !editing) return;
  saving = true;
  $('edit').inert = true;
  $('save').disabled = true;
  try {
    const n = {...editing, title: $('title').value, color: $('color').value,
      state, body: bodyText(), pinned: isPinned()};
    // Remove access before sending edits. Only grant new access once all
    // changes, including replacement photos, are on the server.
    if (editing.state === 'active' && state === 'active') await applySharing(false);
    const saved = await saveNote(api, editing, n);
    if (!saved) {
      closeEditor();
      await refresh();
      return;
    }
    const moved = editing.state !== saved.state;
    editing = saved;
    if (moved) {
      updateMoveButtons(saved);
      showPeople(saved);
    }
    const f = pendingPhoto;
    if (f) {
      const data = await new Promise((resolve, reject) => {
        const r = new FileReader();
        r.onload = () => resolve(r.result.split(',')[1]);
        r.onerror = () => reject(Error('Cannot read photo'));
        r.readAsDataURL(f);
      });
      await api('photos/' + editing.id, {data});
    } else if (f === null) {
      await api('photos/' + editing.id, {removeCover: true});
    }
    if (editing.state === 'active') await applySharing(true);
    closeEditor();
    await refresh();
  } catch (err) {
    status(err.message);
  } finally {
    saving = false;
    $('edit').inert = false;
    $('save').disabled = false;
  }
}
const fractions = {
  '½': 0.5,
  '¼': 0.25,
  '¾': 0.75,
  '⅓': 1 / 3,
  '⅔': 2 / 3,
  '⅛': 0.125,
  '⅜': 0.375,
  '⅝': 0.625,
  '⅞': 0.875
};
function scaled(line, factor) {
  return line.replace(
      /^(\s*(?:[-*] (?:\[[ xX]\] )?)?)(?:(\d+)\s+(\d+)\/(\d+)|(\d+)\/(\d+)|(?:(\d+)\s*)?([½¼¾⅓⅔⅛⅜⅝⅞])|(\d+(?:\.\d+)?))(?=\s|$)/,
      (old, p, w, a, b, c, d, v, f, num) => {
        const q = w ? +w + a / b :
            c       ? c / d :
            f       ? +(v || 0) + fractions[f] :
                      +num;
        return Number.isFinite(q * factor) ?
            p + Number((q * factor).toFixed(3)) :
            old;
      });
}
$('bar').addEventListener('mousedown', e => {
  if (e.target.matches('button')) e.preventDefault();
});
$('bar').onclick = e => {
  const action = e.target.dataset.action;
  if (!action) return;
  if (action === 'scale') {
    $('scaler').hidden = !$('scaler').hidden;
    displayScale();
    return;
  }

  const range = editorRange();
  const first = range ? rowAt(range.startContainer, range.startOffset) : body.firstElementChild;
  const last = range ? rowAt(range.endContainer, range.endOffset, !range.collapsed) : first;
  if (!first || !last) return;
  if (action === 'link') {
    if (first !== last) return;
    if (!range) placeCaret(first, rowStart(first));
    const linkRange = range || editorRange();
    const link = linkRange.startContainer.parentElement?.closest('a');
    const selected = linkRange.toString();
    const url = prompt('Link URL', link?.getAttribute('href') ||
        (/^https?:\/\//i.test(selected) ? selected : 'https://'));
    if (!url) return;
    if (!/^https?:\/\/[^\s)]+$/i.test(url)) return status('Enter an HTTP or HTTPS link.');
    const name = prompt('Display name', link?.textContent || selected || url);
    if (!name) return;
    if (/[\]\r\n]/.test(name)) return status('Use a single-line label without a closing bracket.');
    if (link) linkRange.selectNode(link);
    body.focus();
    getSelection().removeAllRanges();
    getSelection().addRange(linkRange);
    replaceSelection(['[' + name + '](' + url + ')']);
  } else {
    const stop = last.nextElementSibling;
    for (let row = first; row !== stop; row = row.nextElementSibling) {
      if (action === 'indent' || action === 'outdent') {
        if (row.dataset.prefix) indentRow(row, action === 'indent' ? 1 : -1);
        else if (action === 'indent') row.insertBefore(document.createTextNode('  '), row.firstChild);
        else if (row.firstChild?.nodeType === Node.TEXT_NODE)
          row.firstChild.data = row.firstChild.data.replace(/^ {1,2}/, '');
      } else {
        const prefix = listMarker.exec(row.dataset.prefix);
        const isTask = prefix && prefix[3] !== undefined;
        const same = action === 'check' ? isTask : prefix && !isTask;
        let spaces = prefix?.[1] || '';
        if (!prefix && row.firstChild?.nodeType === Node.TEXT_NODE) {
          spaces = row.firstChild.data.match(/^[ \t]*/)[0];
          row.firstChild.deleteData(0, spaces.length);
        }
        rowControls(row, same ? '' : spaces + (action === 'check' ? '- [ ] ' : '- '));
        if (same && spaces) row.prepend(document.createTextNode(spaces));
      }
    }
    if (!range) placeCaret(first, rowStart(first));
    updateBody();
  }
};
window.addEventListener('pageshow', event => {
  if (event.persisted) location.reload();
});
await refresh();
setInterval(() => {
  if (!document.hidden && !$('editor').open && !$('home').hidden) refresh(true);
}, 15000);
