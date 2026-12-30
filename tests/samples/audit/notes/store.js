// Keeps notes in memory. The club's sync service loads and saves them.
const allNotes = new Map();

export const notes = {
  all: () => [...allNotes.values()],
  find: (id) => allNotes.get(id),
  save: (note) => allNotes.set(note.id, note),
  remove: (id) => allNotes.delete(id),
};
