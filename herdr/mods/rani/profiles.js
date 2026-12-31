// Which profile is on screen, what waits in the others, and keeping the profiles mod in step. Touches nothing itself; tested in node.

// The profile whose space is shown. In a space of no profile: the one shown last, else the first.
export const shownProfile = (list, space, last) => list.find(p => p.space === space) ?? list.find(p => p.root === last) ?? list[0];

// Things in a profile that wait for the user.
export const waiting = (snap, blocked = 0) => snap.inbox.length + snap.items.filter(i => i.status === "needs_decision").length + blocked;

export const after = (list, root, step = 1) => list[(list.findIndex(p => p.root === root) + step + list.length) % list.length];

// Some people also have the "profiles" mod, which gives every new space to whichever profile is active there.
// Give our space to its profile of the same name, once per space: if the user moves it later, it stays moved.
export function assign(list, spaces, theirs, done = {}) {
  if (list.length < 2 || !Array.isArray(theirs?.profiles)) return null;
  const map = { ...theirs.spaces }, now = { ...done };
  for (const p of list) {
    const space = spaces.find(s => s.name === p.space && !s.machine);
    const match = theirs.profiles.find(x => x.id === p.id || String(x.name).toLowerCase() === p.name.toLowerCase());
    if (!space || !match || now[space.id]) continue;
    map[space.id] = match.id; now[space.id] = match.id;
  }
  return Object.keys(now).length === Object.keys(done).length ? null : { theirs: { ...theirs, spaces: map }, done: now };
}
