// Use the revision precondition even on retries. Never post a stale snapshot
// under a fresh ID or let untouched fields overwrite another client's work.
export async function saveNote(api, base, edit) {
  const fields = ['title', 'body', 'state', 'color', 'pinned'];
  const changes = fields.filter(key => edit[key] !== base[key]);
  let next = edit;
  for (let attempt = 0; ; attempt++) {
    try {
      return await api('notes', next);
    } catch (error) {
      if (error.status !== 409 || attempt >= 2) throw error;
      const latest = (await api('notes')).find(note => note.id === base.id);
      if (!latest) return null;
      if (changes.every(key => edit[key] === latest[key])) return latest;
      next = {...latest};
      for (const key of changes) next[key] = edit[key];
    }
  }
}
