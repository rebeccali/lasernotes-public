import assert from 'node:assert/strict';
import test from 'node:test';
import {saveNote} from '../web/save.mjs';

const base = {id: 'original', rev: '1', title: 'List', body: '- [ ] Bread', state: 'active', pinned: false, color: 'sage'};
const edit = {...base, body: '- [x] Bread'};
const latest = {...base, rev: '2', body: 'Other text', pinned: true, state: 'trash'};
function conflict() { throw Object.assign(new Error('stale'), {status: 409}); }

test('changes only the edited field and retains the original ID across repeated conflicts', async () => {
  let attempts = 0;
  const result = await saveNote((path, submitted) => {
    assert.equal(path, 'notes');
    if (!submitted) return [{...latest, rev: String(attempts + 1)}];
    assert.equal(submitted.id, base.id);
    if (++attempts < 3) conflict();
    return submitted;
  }, base, edit);
  assert.deepEqual(result, {...latest, rev: '3', body: edit.body});
});

test('deletion wins, and a previously accepted edit does not need a second POST', async () => {
  for (const remote of [[], [{...latest, body: edit.body}]]) {
    let posts = 0;
    const result = await saveNote((_, submitted) => {
      if (!submitted) return remote;
      posts++;
      conflict();
    }, base, edit);
    assert.equal(result, remote[0] ?? null);
    assert.equal(posts, 1);
  }
});

test('persistent contention stops after two retries', async () => {
  let posts = 0;
  await assert.rejects(saveNote((_, submitted) => {
    if (!submitted) return [latest];
    posts++;
    conflict();
  }, base, edit), /stale/);
  assert.equal(posts, 3);
});
