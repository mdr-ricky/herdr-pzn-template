// PR and Issue: the same sheet over the two lists.
import { div } from "gpui-kit";
import { h_flex, v_flex, Input, InputState, TextView } from "gpui-base";
import { setShared, theme } from "herdr";
import { act, ago, autoMinutes, openUrl, plural, refreshForge, script, stamp, store, who } from "./data.js";
import { C, Composer, btn, chip, heading, icon, label, linkRow, mono, rich, slab, stat } from "./ui.js";
import { linksOnly } from "./text.js";
import { empty, sheet, split } from "./frame.js";

const DAY = 86400000, PAGE = 40;
const stale = x => Date.now() - Date.parse(x.updated) > 30 * DAY;
const has = role => x => x.roles.includes(role);
// What a PR needs from its owner. Only sure facts: unknown never counts.
const problems = x => [x.status?.ci === "fail" && "CI failed", x.status?.conflict === true && "conflicts with the target branch", x.status?.review === "changes" && "reviewer requested changes"].filter(Boolean);
const broken = x => has("mine")(x) && problems(x).length > 0;
const CI = { pass: ["CI PASSED", C.green, "circle-check"], fail: ["CI FAILED", C.red, "x"], run: ["CI RUNNING", C.purple, "spinner"], none: ["NO CI", C.grey, "minus"] };
const REVIEW = { approved: ["APPROVED", C.green, "check"], changes: ["CHANGES REQUESTED", C.orange, "square-pen"], pending: ["NOT REVIEWED", C.grey, "eye"] };
function statusChips(x, full) {
  const s = x.status ?? {}, t = theme(), put = ([text, color, glyph]) => chip(text, color === C.grey ? t.muted : color, color === C.red, glyph);
  return [(full || s.ci !== "none") && put(CI[s.ci] ?? ["CI ?", C.grey, "help"]),
    s.conflict === true ? put(["CONFLICT", C.red, "git-compare"]) : full && put(s.conflict === false ? ["NO CONFLICT", C.green, "git-compare"] : ["CONFLICT ?", C.grey, "help"]),
    (REVIEW[s.review] || full) && put(REVIEW[s.review] ?? ["REVIEW ?", C.grey, "help"])].filter(Boolean);
}
const FILTERS = {
  prs: [["review", "TO REVIEW", x => has("review")(x) && !x.draft], ["mine", "MY PRS", has("mine")], ["fix", "NEEDS FIX", broken], ["stale", "STALE 30+", stale], ["draft", "DRAFT", x => x.draft], ["all", "ALL", () => true]],
  issues: [["assigned", "ASSIGNED TO ME", has("assigned")], ["mine", "CREATED BY ME", has("mine")], ["stale", "STALE 30+", stale], ["all", "ALL", () => true]],
};

export class ForgeView {
  constructor(p) {
    this.kind = p.view; this.pr = this.kind === "prs"; this.filter = FILTERS[this.kind][0][0]; this.max = PAGE; this.notes = {}; this.checks = {};
    this.search = InputState.new({ placeholder: "Search title, repo#number, label, person…" });
    this.search.on("change", (_e, cx) => { this.max = PAGE; cx.notify(); });
    this.composer = new Composer(`Write to ${who()} about this ${this.pr ? "PR" : "issue"}… (Enter sends, Shift+Enter for a new line)`, text => act("forge", ["send", "--", this.now?.id ?? "", text], `Sent to ${who()}`));
  }
  rows() {
    const q = this.search.value().toLowerCase(), test = FILTERS[this.kind].find(f => f[0] === this.filter)[2];
    return store.forge[this.kind].filter(x => test(x) && (!q || `${x.title} ${x.key} ${x.labels.join(" ")} ${x.author} ${x.assignees.join(" ")}`.toLowerCase().includes(q)));
  }
  key(e) {
    if (e.key !== "up" && e.key !== "down") return false;
    const r = this.rows().slice(0, this.max), i = r.indexOf(this.now);
    this.at = r[Math.max(0, Math.min(r.length - 1, i + (e.key === "down" ? 1 : -1)))]?.id; this.armed = null; return true;
  }
  load(x, cx) {
    if (this.notes[x.id]) return;
    this.notes[x.id] = { busy: true };
    cx.spawn(async cx => { try { this.notes[x.id] = { rows: JSON.parse(await script("forge", ["comments", "--", x.id])) }; } catch (e) { this.notes[x.id] = { error: String(e.message ?? e) }; } cx.notify(); });
  }
  // Names of failed checks: one call per refresh, only for the PR on screen.
  loadChecks(x, cx) {
    const key = `${x.id}|${store.forge.at}`;
    if (x.status?.ci !== "fail" || this.checks[key]) return;
    this.checks[key] = { busy: true };
    cx.spawn(async cx => { try { this.checks[key] = { rows: JSON.parse(await script("forge", ["checks", "--", x.id])) }; } catch (e) { this.checks[key] = { error: String(e.message ?? e) }; } cx.notify(); });
  }
  // Two clicks, like the choices in the Inbox. It only sends a message to Rani.
  askFix(x, cx) {
    if (this.sending) return;
    if (this.armed !== x.id) { this.armed = x.id; cx.notify(); return; }
    this.sending = true; cx.notify();
    cx.spawn(async cx => { await act("forge", ["send", "--", x.id, `Please fix this PR: ${problems(x).join(", ")}.`], `Sent to ${who()}`); this.sending = false; this.armed = null; cx.notify(); });
  }
  role(x) { return x.roles.includes("review") ? ["REVIEW", C.cyan] : x.roles.includes("assigned") ? ["ASSIGNED", C.lime] : [this.pr ? "MY PR" : "CREATED BY ME", C.purple]; }
  row(x) {
    const t = theme(), sel = x === this.now, old = stale(x), [, color] = this.role(x);
    return div().w_full().mb(9).opacity(old && !sel ? 0.65 : 1).child(slab(sel ? C.lime : C.grey, h_flex().w_full().p(9).gap(9).items_start()
      .child(h_flex().size(28).flex_none().items_center().justify_center().bg(old ? "#00000000" : color).border(1.5).border_color(old ? C.grey : color).text_color(old ? t.muted : C.ink).child(icon(this.pr ? "pr" : "issue", 14)))
      .child(v_flex().flex_1().min_w(0).gap(5).child(h_flex().w_full().items_start().gap(8).child(div().flex_1().min_w(0).text_size(12).line_height("16px").font_semibold().child(x.title)).child(mono(ago(x.updated), 9.5).flex_none().text_color(t.muted)))
        .child(mono(`${x.key.split("/").pop()} · ${x.author}`, 10).truncate().text_color(t.muted))
        .child(h_flex().flex_wrap().gap(4).children(this.pr ? statusChips(x) : []).when(x.draft, el => el.child(chip("DRAFT", t.dim))).when(old, el => el.child(chip("STALE 30+ DAYS", t.dim))).children(x.labels.slice(0, 3).map(l => chip(l, C.aqua, true))).when(x.comments > 0, el => el.child(rich(`{message} ${x.comments}`, 9.5).text_color(t.muted))))),
      { id: `f-${x.id}`, border: sel ? C.lime : C.grey, on: (_e, cx) => { this.at = x.id; this.armed = null; cx.notify(); } }));
  }
  detail(x) {
    const t = theme(), n = this.notes[x.id] ?? {}, k = this.checks[`${x.id}|${store.forge.at}`] ?? {}, sent = store.snap.sent[x.id], [role, color] = this.role(x), days = (Date.now() - Date.parse(x.created)) / DAY;
    const box = (c, name, big, sub) => slab(c, v_flex().p(9).gap(5).child(label(name)).child(div().text_size(14).font_bold().text_color(c).child(String(big))).child(mono(sub, 9.5)), { off: 3, id: `d-${name}` });
    return [v_flex().id(`fd-${x.id}`).flex_1().min_h(0).px(20).py(14).overflow_y_scrollbar().mode("hover")
      .child(h_flex().flex_wrap().gap(6).child(chip(role, color, true)).child(chip(x.host === "github.com" ? "GITHUB" : "GITLAB", C.cyan)).children(this.pr ? statusChips(x, true) : []).children(x.labels.map(l => chip(l, C.aqua, true))))
      .child(mono(x.key, 11).mt(9).font_bold().text_color(C.cyan)).child(div().w_full().mt(7).text_size(18).line_height("24px").font_bold().child(x.title))
      .child(mono(`by ${x.author} · created ${stamp(x.created)} (${ago(x.created, true)}) · updated ${ago(x.updated, true)}`, 10).mt(7).mb(10).text_color(t.muted))
      .child(h_flex().flex_wrap().gap(9).items_stretch().child(box(days > 30 ? C.orange : C.green, "AGE", ago(x.created, true).replace(" ago", ""), `updated ${ago(x.updated, true)}`)).child(box(C.white, "ASSIGNEES", x.assignees.length, x.assignees.join(", ") || "nobody yet"))
        .child(box(C.white, "MILESTONE", x.milestone ? "yes" : "—", x.milestone ?? "no milestone")).child(box(C.purple, "COMMENTS", x.comments, x.draft ? "draft" : "open")))
      .when(this.pr && x.status?.ci === "fail", el => el.child(v_flex().w_full().mt(12).p(10).gap(5).border(1.5).border_color(C.red).border_l(5).bg(t.raised).child(mono(`FAILED CHECKS${k.rows?.length ? ` · ${k.rows.length}` : ""}`, 9.5).font_bold().text_color(C.red))
        .children(k.rows?.length ? k.rows.map(name => mono(name, 11).w_full()) : [mono(k.error ?? (k.rows ? "No readable names." : "Fetching…"), 10).text_color(t.muted)])))
      .child(heading("01", "LINK")).child(linkRow("link", { label: `${x.key} on ${x.host === "github.com" ? "GitHub" : "GitLab"}`, url: x.url }, () => openUrl(x.url)))
      .child(heading("02", "LATEST COMMENTS")).children(n.rows?.length ? n.rows.map((c, i) => v_flex().w_full().mb(7).p(9).gap(4).border(1).border_color(C.grey).border_l(4).bg(t.raised).child(mono(`${c.by} · ${stamp(c.at)}`, 9.5).font_bold().text_color(C.cyan)).child(div().w_full().text_size(11.5).line_height("16px").child(c.text))) : [mono(n.error ?? (n.rows ? "No comments yet." : "Fetching…"), 10).text_color(t.muted)])
      .child(heading("03", "DESCRIPTION")).child(div().w_full().p(12).border(1.5).border_color(C.grey).text_size(12).child(x.body ? TextView.markdown(`b-${x.id}`, linksOnly(x.body)).raw_html(false).selectable(true) : "No description.")),
      v_flex().flex_none().px(20).py(11).gap(8).border_t(1.5).border_color(C.white).child(h_flex().w_full().gap(7).items_center().child(mono(`SEND TO ${who().toUpperCase()} · ${x.key.split("/").pop().toUpperCase()}`, 10).font_bold().text_color(C.lime)).child(mono(sent ? `last sent ${stamp(sent)}` : "never sent", 10).text_color(t.muted)).child(div().flex_1())
        .when(this.pr && broken(x), el => el.child(btn("fix", this.armed !== x.id ? `{pickaxe} ASK ${who().toUpperCase()} TO FIX IT` : this.sending ? "SENDING…" : "CLICK AGAIN TO SEND", (_e, cx) => this.askFix(x, cx), { solid: this.armed === x.id ? C.lime : null, color: C.orange, small: true })))).child(this.composer.render("forge"))];
  }
  render(cx) {
    const t = theme(), all = store.forge[this.kind], rows = this.rows(), shown = rows.slice(0, this.max), auto = autoMinutes();
    this.now = shown.find(x => x.id === this.at) ?? shown[0];
    if (this.now) { this.load(this.now, cx); if (this.pr) this.loadChecks(this.now, cx); }
    const count = id => all.filter(FILTERS[this.kind].find(f => f[0] === id)[2]).length, first = count(FILTERS[this.kind][0][0]), errors = Object.keys(store.forge.errors);
    const title = this.pr ? (first ? `${plural(first, "PR")} waiting for your review {eye}` : "No PRs are waiting {coffee}") : first ? `${plural(first, "issue")} assigned · ${count("mine")} created by me {eye}` : `Nothing assigned · ${plural(count("mine"), "issue")} created by me`;
    const right = [...FILTERS[this.kind].slice(0, this.pr ? 4 : 3).map(([id, name]) => stat(name.replace(" TO ME", ""), count(id), id === "stale" ? C.orange : id === "fix" && count(id) ? C.red : null)),
      v_flex().flex_none().gap(4).items_end().child(btn("fr", store.busy ? "{refresh} FETCHING…" : "{refresh} REFRESH", (_e, cx) => cx.spawn(refreshForge), { color: store.busy ? C.purple : null, small: true })).child(h_flex().gap(3).items_center().child(mono("AUTO", 9).text_color(t.muted)).children([5, 10, 15, 30, 0].map(m => btn(`a-${m}`, m ? `${m}m` : "off", () => setShared("rani.auto", m), { solid: auto === m ? C.lime : null, small: true }).px(4))))];
    return sheet(this.pr ? C.orange : C.purple, this.pr ? "PRs" : "ISSUES", title, `updated ${stamp(store.forge.at)} (${ago(store.forge.at, true)}) · ${all.length} open${errors.length ? ` · failed: ${errors.join(", ")}` : ""}`, right,
      split(390, v_flex().size_full().min_h(0)
        .child(v_flex().flex_none().p(10).gap(8).border_b(1.5).border_color(C.grey).child(h_flex().flex_wrap().gap(5).children(FILTERS[this.kind].map(([id, name]) => btn(`ff-${id}`, `${name} ${count(id)}`, (_e, cx) => { this.filter = id; this.max = PAGE; cx.notify(); }, { solid: this.filter === id ? C.lime : null, small: true }))))
          .child(Input.new(this.search).h(28).px(9).border(1.5).border_color(C.grey).bg(t.background).text_size(11.5).text_color(t.foreground)))
        .child(v_flex().id(`fl-${this.filter}`).flex_1().min_h(0).p(10).overflow_y_scrollbar().mode("hover").children(shown.map(x => this.row(x)))
          .when(rows.length > shown.length, el => el.child(btn("more", `SHOW MORE (${rows.length - shown.length})`, (_e, cx) => { this.max += PAGE; cx.notify(); }))).when(!rows.length, el => el.child(mono("Nothing in this filter.", 10).text_color(t.muted)))),
      this.now ? v_flex().size_full().min_h(0).children(this.detail(this.now)) : empty(this.pr ? "No PRs here {coffee}" : "No issues here {coffee}", "Try another filter, or click REFRESH.")));
  }
}
