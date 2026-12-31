// Data for every Rani view: files written by the scripts in Rani's folder (ROOT), plus Herdr's live agents.
import { ROOT } from "./local.js"; // written by install.py
import { agents, exec, home, notify, readTextFile, setShared, shared, spaces, watchFolder, window } from "herdr";

const EMPTY = { config: { boss: "Partner", coordinator: "rani", name: "Rani", space: "kerja", max_workers: 3, laptop: "auto", mode: { id: "programmer-gaji-umr", poll: 15 } }, inbox: [], inbox_closed: [], items: [], stats: {}, usage: {}, izin: [], sent: {}, adapters: [], forge: { daily: {}, repos: [], errors: {} } };
// Module state is shared by all copies of this mod; setShared("rani.rev") redraws them.
export const store = { snap: EMPTY, forge: { prs: [], issues: [], errors: {} }, busy: false, size: { width: 1200, height: 760 }, open: null };
const bump = () => setShared("rani.rev", Date.now());

export async function script(name, args, timeout = 60000) {
  const r = await exec("python3", ["-I", `${ROOT}/scripts/${name}.py`, ...args], { cwd: ROOT, timeout });
  if (r.code !== 0) throw new Error((r.stderr || r.stdout).trim().split("\n").pop() || `${name} failed`);
  return r.stdout;
}

export async function reload() {
  try {
    await script("snapshot", []);
    const text = await readTextFile(`${ROOT}/data/snapshot.json`);
    if (text) store.snap = { ...EMPTY, ...JSON.parse(text) };
    store.error = null;
  } catch (e) { store.error = String(e.message ?? e); }
  bump();
}

export async function loadForge() {
  // Can pass readTextFile's 1 MiB cap, so it goes through cat.
  const r = await exec("cat", [`${ROOT}/data/forge.json`]);
  if (r.code === 0) { const f = JSON.parse(r.stdout); store.forge = { prs: f.prs ?? [], issues: f.issues ?? [], errors: f.errors ?? {}, at: f.at }; }
  bump();
}

export const autoMinutes = () => shared("rani.auto") ?? store.snap.config.mode.poll;
export const refreshForge = () => pullForge([]);
// With --due the script skips when another fetch runs or the data is fresh: the notify job (scripts/notify.py) fetches too.
async function pullForge(due) {
  if (store.busy) return;
  store.busy = true; bump();
  try { await script("forge", ["refresh", ...due], 180000); await loadForge(); await reload(); }
  catch (e) { notify({ title: "Could not fetch PRs/issues", body: String(e.message ?? e), level: "error" }); }
  store.busy = false; bump();
}

// Message adapters (Mattermost, ...) put their items in the Inbox. A failure stays on the Inbox header, no popup.
export async function refreshAdapters(due = true) {
  if (store.pulling) return;
  store.pulling = true; bump();
  try { await script("adapter", ["refresh", ...(due ? ["--due"] : [])], 240000); } catch (e) { if (!due) notify({ title: "Adapter failed", body: String(e.message ?? e), level: "error" }); }
  store.pulling = false; await reload();
}
const adapterDue = () => store.snap.adapters.some(a => a.enabled && Date.now() - Date.parse(a.tried ?? 0) >= a.minutes * 60000);

const sleep = (cx, ms) => new Promise(done => cx.timer.after(ms, () => done()));

// One poller, run by the tab bar (always on screen).
export function poll(cx) {
  cx.spawn(async () => { await loadForge(); await reload(); });
  cx.spawn(async cx => {
    for (;;) {
      const paths = await watchFolder(`${ROOT}/data`);
      if (!paths.some(p => /\/(inbox|tracker|forge|sent|adapters)\.json$|izin\.jsonl$|\/usage\/[^/]+\.json$/.test(p))) continue;
      await sleep(cx, 400);
      if (!store.busy && paths.some(p => p.endsWith("/forge.json"))) await loadForge();
      await reload();
      // Status lines write often while agents work.
      if (!paths.some(p => /(inbox|tracker)\.json$/.test(p))) await sleep(cx, 4000);
    }
  });
  cx.timer.every(60000, cx => {
    if (!window()?.visible) return;
    const auto = autoMinutes(), age = (Date.now() - Date.parse(store.snap.forge.at ?? 0)) / 60000;
    cx.spawn(async () => { if (auto && age >= auto) await pullForge(["--due", String(auto)]); else await reload(); if (adapterDue()) await refreshAdapters(); });
  });
}

// Runs a script for a click; says so when it fails. True when it worked.
export async function act(name, args, ok) {
  try { await script(name, args); if (ok) notify({ title: ok, level: "success", timeout: 2500 }); await reload(); return true; }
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
export const liveCount = () => (spaceOf()?.tabs ?? []).filter(t => t.name.startsWith("w-")).length;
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
