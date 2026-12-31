// Data for every Rani view: files written by the scripts in Rani's folder (ROOT), plus Herdr's live agents.
import { ROOT } from "./local.js"; // written by install.py
import { after, assign, shownProfile, waiting } from "./profiles.js";
import { agents, exec, home, notify, props, readTextFile, setShared, shared, spaces, watchFolder, window } from "herdr";

const EMPTY = { config: { boss: "Partner", coordinator: "rani", name: "Rani", space: "kerja", max_workers: 3, laptop: "auto", mode: { id: "programmer-gaji-umr", poll: 15 } }, inbox: [], inbox_closed: [], items: [], stats: {}, usage: {}, izin: [], sent: {}, adapters: [], accounts: {}, forge: { daily: {}, repos: [], errors: {} } };
// Module state is shared by all copies of this mod; setShared("rani.rev") redraws them. Every profile has its own folder ("root") and its own data here.
const per = new Map();
const at = root => { if (!per.has(root)) per.set(root, { snap: EMPTY, forge: { prs: [], issues: [], errors: {} }, busy: false, pulling: false, error: null }); return per.get(root); };
export const store = {
  size: { width: 1200, height: 760 }, open: null, small: new Set(), last: ROOT,
  list: [{ id: "main", name: "Main", root: ROOT, space: EMPTY.config.space, coordinator: "rani" }],
  get snap() { return at(root()).snap; }, get forge() { return at(root()).forge; }, get busy() { return at(root()).busy; }, get error() { return at(root()).error; },
};
const bump = () => setShared("rani.rev", Date.now());
// A dialog keeps the profile it was opened in; everything else follows the space on screen.
export const shownRoot = () => store.last = shownProfile(store.list, spaces().find(s => s.active)?.name, store.last).root;
export const root = () => { const mine = props()?.root; return store.list.some(p => p.root === mine) ? mine : shownRoot(); };
export const me = () => store.list.find(p => p.root === root()) ?? store.list[0];
export const several = () => store.list.length > 1;
export const profileOfSpace = space => store.list.find(p => p.space === space?.name);
export const itemIn = (space, tab) => { const p = profileOfSpace(space); return p ? at(p.root).snap.items.find(i => `w-${i.id}` === tab.name) : null; };
const blockedIn = p => { const id = spaces().find(s => s.name === p.space)?.id; return id ? agents().filter(a => a.space === id && a.status === "blocked").length : 0; };
export const waitingIn = p => waiting(at(p.root).snap, blockedIn(p));
export const waitingElsewhere = () => store.list.filter(p => p.root !== root()).reduce((n, p) => n + waitingIn(p), 0);

export async function script(name, args, timeout = 60000, dir = root()) {
  const r = await exec("python3", ["-I", `${dir}/scripts/${name}.py`, ...args], { cwd: dir, timeout });
  if (r.code !== 0) throw new Error((r.stderr || r.stdout).trim().split("\n").pop() || `${name} failed`);
  return r.stdout;
}

export async function reload(dir = root()) {
  const s = at(dir);
  try {
    await script("snapshot", [], 60000, dir);
    const text = await readTextFile(`${dir}/data/snapshot.json`);
    if (text) s.snap = { ...EMPTY, ...JSON.parse(text) };
    s.error = null;
  } catch (e) { s.error = String(e.message ?? e); }
  bump();
}

export async function loadForge(dir = root()) {
  // Can pass readTextFile's 1 MiB cap, so it goes through cat.
  const r = await exec("cat", [`${dir}/data/forge.json`]);
  if (r.code === 0) { const f = JSON.parse(r.stdout); at(dir).forge = { prs: f.prs ?? [], issues: f.issues ?? [], errors: f.errors ?? {}, at: f.at }; }
  bump();
}

export const autoMinutes = () => shared("rani.auto") ?? store.snap.config.mode.poll;
export const refreshForge = () => pullForge([], root());
// With --due the script skips when another fetch runs or the data is fresh: the notify job (scripts/notify.py) fetches too.
async function pullForge(due, dir) {
  const s = at(dir);
  if (s.busy) return;
  s.busy = true; bump();
  try { await script("forge", ["refresh", ...due], 180000, dir); await loadForge(dir); await reload(dir); }
  catch (e) { notify({ title: "Could not fetch PRs/issues", body: String(e.message ?? e), level: "error" }); }
  s.busy = false; bump();
}

// Message adapters (Mattermost, ...) put their items in the Inbox. A failure stays on the Inbox header, no popup.
export async function refreshAdapters(due = true, dir = root()) {
  const s = at(dir);
  if (s.pulling) return;
  s.pulling = true; bump();
  try { await script("adapter", ["refresh", ...(due ? ["--due"] : [])], 240000, dir); } catch (e) { if (!due) notify({ title: "Adapter failed", body: String(e.message ?? e), level: "error" }); }
  s.pulling = false; await reload(dir);
}
const adapterDue = dir => at(dir).snap.adapters.some(a => a.enabled && Date.now() - Date.parse(a.tried ?? 0) >= a.minutes * 60000);

const sleep = (cx, ms) => new Promise(done => cx.timer.after(ms, () => done()));
const watched = new Set();

async function watch(cx, dir) {
  if (watched.has(dir)) return;
  watched.add(dir);
  try {
    await loadForge(dir); await reload(dir);
    while (store.list.some(p => p.root === dir)) {
      const paths = await watchFolder(`${dir}/data`);
      if (!paths.some(p => /\/(inbox|tracker|forge|sent|adapters|accounts)\.json$|izin\.jsonl$|\/usage\/[^/]+\.json$/.test(p))) continue;
      await sleep(cx, 400);
      if (!at(dir).busy && paths.some(p => p.endsWith("/forge.json"))) await loadForge(dir);
      await reload(dir);
      // Status lines write often while agents work.
      if (!paths.some(p => /(inbox|tracker)\.json$/.test(p))) await sleep(cx, 4000);
    }
  } finally { watched.delete(dir); }
}

export async function loadProfiles() {
  try { const list = JSON.parse(await script("profile", ["list", "--json"], 20000, ROOT)); if (list.length) store.list = list; }
  catch (e) { at(ROOT).error = String(e.message ?? e); }
  const next = assign(store.list, spaces(), shared("profiles"), shared("rani.assigned") ?? {});
  if (next) { setShared("profiles", next.theirs); setShared("rani.assigned", next.done); }
  bump();
}

async function turn(dir) {
  const s = at(dir), auto = shared("rani.auto") ?? s.snap.config.mode.poll, age = (Date.now() - Date.parse(s.snap.forge.at ?? 0)) / 60000;
  if (Object.values(s.snap.config.account ?? {}).some(Boolean)) await script("profile", ["check", "--due", String(s.snap.config.mode.poll)], 60000, dir).catch(() => {});
  if (auto && age >= auto) await pullForge(["--due", String(auto)], dir); else await reload(dir);
  if (adapterDue(dir)) await refreshAdapters(true, dir);
}

// One poller for all profiles, run by the tab bar (always on screen). One profile after the other, to stay light.
export function poll(cx) {
  const start = async cx => { await loadProfiles(); for (const p of store.list) cx.spawn(cx => watch(cx, p.root)); };
  cx.spawn(start);
  cx.timer.every(60000, cx => {
    if (!window()?.visible) return;
    cx.spawn(async cx => { await start(cx); for (const p of store.list) await turn(p.root); });
  });
}

// Shows another profile's space, and starts its coordinator if needed. Workers keep running.
export async function switchProfile(id) {
  try { await script("profile", ["switch", "--", id], 60000, ROOT); await loadProfiles(); }
  catch (e) { notify({ title: "Could not switch", body: String(e.message ?? e), level: "error" }); }
}
export const switchBy = step => { if (several()) return switchProfile(after(store.list, shownRoot(), step).id); };

// Runs a script for a click; says so when it fails. True when it worked.
export async function act(name, args, ok) {
  const dir = root();
  try { await script(name, args, 60000, dir); if (ok) notify({ title: ok, level: "success", timeout: 2500 }); await reload(dir); await loadProfiles(); return true; }
  catch (e) { notify({ title: "Failed", body: String(e.message ?? e), level: "error" }); return false; }
}

export const openUrl = url => { if (/^https?:\/\//.test(url)) exec("sh", ["-c", 'if [ "$(uname)" = Darwin ]; then open "$1"; else xdg-open "$1"; fi', "open", url]); };
export const copy = text => { exec("sh", ["-c", 'if command -v pbcopy >/dev/null; then printf %s "$1" | pbcopy; elif command -v wl-copy >/dev/null; then printf %s "$1" | wl-copy; else printf %s "$1" | xclip -selection clipboard; fi', "copy", text]); notify({ title: "Copied", timeout: 1500 }); };

export const who = () => store.snap.config.name;
export const spaceOf = () => spaces().find(s => s.name === store.snap.config.space);
export const agentOf = tab => agents().find(a => a.tab === tab?.id);
export const itemOf = tabName => store.snap.items.find(i => `w-${i.id}` === tabName);
export const tabOf = item => spaceOf()?.tabs.find(t => t.name === `w-${item.id}`);
export const openItems = () => store.snap.items.filter(i => !["done", "dropped"].includes(i.status));
// The worker limit protects RAM, so it counts the workers of every profile.
export const liveCount = () => spaces().filter(profileOfSpace).flatMap(s => s.tabs).filter(t => t.name.startsWith("w-")).length;
export const live = item => { const t = tabOf(item); return t ? agentOf(t)?.status ?? "idle" : null; };
export const decisions = () => openItems().filter(i => i.status === "needs_decision");

export const pad = n => String(n).padStart(2, "0");
export const plural = (n, one, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;
export function stamp(iso) { if (!iso) return "-"; const d = new Date(iso); return `${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`; }
export function ago(t, long = false) {
  if (!t) return "-";
  const m = Math.max(0, (Date.now() - (typeof t === "number" ? t : Date.parse(t))) / 60000);
  const [n, s, l] = m < 60 ? [m, "m", "minute"] : m < 1440 ? [m / 60, "h", "hour"] : [m / 1440, "d", "day"];
  return long ? (m < 1 ? "just now" : `${plural(Math.floor(n), l)} ago`) : m < 1 ? "<1m" : `${Math.floor(n)}${s}`;
}
export const money = n => `$${(n ?? 0) >= 100 ? Math.round(n) : (n ?? 0).toFixed(2)}`;
export const dayKey = d => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
export const greeting = () => { const h = new Date().getHours(); return h < 4 ? "Up late {moon}" : h < 11 ? "Good morning {sun}" : h < 15 ? "Good day {sun-cloud}" : h < 18 ? "Good afternoon {sunset}" : h < 22 ? "Good evening {moon}" : "Up late {moon}"; };
export const tilde = p => (p ?? "").replace(home(), "~");
