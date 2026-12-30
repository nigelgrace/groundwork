// Keeps notes and users in memory. The club's sync service loads and saves them.
const allNotes = new Map();
const allUsers = new Map();

export const notes = {
  all: () => [...allNotes.values()],
  find: (id) => allNotes.get(id),
  save: (note) => allNotes.set(note.id, note),
  remove: (id) => allNotes.delete(id),
  removeAll: () => allNotes.clear(),
};

export const users = {
  find: (id) => allUsers.get(id),
  findByResetToken: (token) =>
    [...allUsers.values()].find((user) => user.resetToken && user.resetToken === token),
  save: (user) => allUsers.set(user.id, user),
};
