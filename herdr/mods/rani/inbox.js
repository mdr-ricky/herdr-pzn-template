import { div } from "gpui-kit";
import { h_flex, v_flex, Input, InputState, TextView } from "gpui-base";
import { closeOverlay, props, theme } from "herdr";
import { act, ago, copy, dayKey, openUrl, plural, refreshAdapters, stamp, store, who } from "./data.js";
import { C, Composer, btn, chip, heading, history, icon, linkRow, mono, rich, slab, stat } from "./ui.js";
import { linksOnly } from "./text.js";
import { empty, open, sheet, shut, split } from "./frame.js";

const TYPE = { decision: ["scale", "DECISION", C.lime], todo: ["pin", "TODO", C.pink], review: ["search", "REVIEW", C.cyan], reply: ["message", "REPLY", C.purple] };
const URGENCY = { today: ["TODAY", C.lime], urgent: ["URGENT", C.red] };

export class InboxView {
  constructor(p) {
    this.at = p.item ?? null; this.filter = "all";
    this.composer = new Composer(`Write to ${who()} about this item… (Enter sends, Shift+Enter for a new line)`, text => act("inbox", ["send", "--", this.current()?.id ?? "", text], `Sent to ${who()}`));
  }
  rows() { const all = store.snap.inbox; return this.filter === "all" ? all : all.filter(i => i.type === this.filter); }
  current() { const r = this.rows(); return r.find(i => i.id === this.at) ?? r[0]; }
  key(e) {
    if (e.key !== "up" && e.key !== "down") return false;
    const r = this.rows(), i = r.indexOf(this.current());
    this.at = r[Math.max(0, Math.min(r.length - 1, i + (e.key === "down" ? 1 : -1)))]?.id; return true;
  }
  row(it, on) {
    const t = theme(), [mark, name, color] = TYPE[it.type], sel = it === this.current();
    return div().w_full().mb(9).child(slab(sel ? C.lime : C.grey, h_flex().w_full().p(9).gap(9).items_start()
      .child(h_flex().size(28).flex_none().items_center().justify_center().bg(color).text_color(C.ink).child(icon(mark, 16)))
      .child(v_flex().flex_1().min_w(0).gap(5).child(h_flex().w_full().items_start().gap(8).child(div().flex_1().min_w(0).text_size(12).line_height("16px").font_semibold().child(it.title)).child(mono(ago(it.created), 9.5).flex_none().text_color(t.muted)))
        .when(Boolean(it.now), el => el.child(div().w_full().pl(6).border_l(2).border_color(C.cyan).child(mono(it.now, 10).font_bold().text_color(C.cyan)))).child(mono(`${it.from} · ${it.source}`, 10).text_color(t.muted))
        .child(h_flex().gap(4).child(chip(name, color)).when(Boolean(URGENCY[it.urgency]), el => el.child(chip(...URGENCY[it.urgency], true))).when(Boolean(it.sent_at), el => el.child(chip(`${who().toUpperCase()} ${stamp(it.sent_at).slice(6)}`, C.green, false, "send"))))), { id: `in-${it.id}`, border: sel ? C.lime : C.grey, on }));
  }
  detail(it) {
    const t = theme(), [mark, name, color] = TYPE[it.type]; let n = 0;
    const head = text => heading(String(++n).padStart(2, "0"), text);
    return [v_flex().id("in-detail").flex_1().min_h(0).px(20).py(14).overflow_y_scrollbar().mode("hover")
      .child(h_flex().gap(6).items_center().child(chip(name, color, true, mark)).when(Boolean(URGENCY[it.urgency]), el => el.child(chip(...URGENCY[it.urgency], true))).child(mono(`${it.id.toUpperCase()} · CREATED ${stamp(it.created)} (${ago(it.created, true).toUpperCase()}) · UPDATED ${stamp(it.updated)}`, 9.5).text_color(t.muted)))
      .child(div().w_full().mt(8).mb(10).text_size(19).line_height("25px").font_bold().child(it.title))
      .when(Boolean(it.now), el => el.child(v_flex().w_full().mb(10).p(10).gap(5).border(1.5).border_color(C.cyan).border_l(5).bg(t.raised).child(mono(`CURRENT STATUS · ${ago(it.now_at, true)}`, 9.5).font_bold().text_color(C.cyan)).child(mono(it.now, 12).font_bold())))
      .when(Boolean(it.ask), el => // dark ground: messages can be long
        el.child(v_flex().w_full().min_w(0).p(11).gap(6).border(1.5).border_color(C.grey).bg(t.raised).child(mono("WHAT IS ASKED", 9.5).font_bold().text_color(t.muted))
          .child(div().w_full().text_size(12.5).line_height("18px").child(TextView.markdown(`ask-${it.id}`, linksOnly(it.ask)).raw_html(false).selectable(true)))))
      .child(head("ORIGIN")).child(h_flex().gap(26).children([["FROM", it.from, t.foreground], ["SOURCE", it.source, C.cyan]].map(([a, b, c]) => v_flex().gap(4).child(mono(a, 9.5).text_color(t.muted)).child(mono(b, 12).font_bold().text_color(c)))))
      .when(it.links.length > 0, el => el.child(head(`LINKS (${it.links.length})`)).children(it.links.map((l, i) => linkRow(`l-${i}`, l, () => openUrl(l.url)))))
      .when(Boolean(it.context), el => el.child(head(`CONTEXT FROM ${who().toUpperCase()}`)).child(div().w_full().text_size(12).line_height("18px").child(it.context)))
      .when(it.options.length > 0, el => el.child(head(`OPTIONS · CLICK TO SEND TO ${who().toUpperCase()}`)).children(it.options.map((o, i) => h_flex().id(`o-${i}`).w_full().mb(6).px(11).py(9).gap(9).items_center().border(1.5).border_color(C.grey).bg(this.armed === it.id + i ? C.lime : t.raised).text_color(this.armed === it.id + i ? C.ink : t.foreground)
        .cursor_pointer().hover(s => s.border_color(C.lime)).on_click((_e, cx) => {
          if (this.sending) return;
          if (this.armed !== it.id + i) { this.armed = it.id + i; cx.notify(); return; }
          this.sending = true; cx.notify();
          cx.spawn(async cx => { const ok = await act("inbox", ["send", "--choice", "--", it.id, o], `Choice sent to ${who()}`); this.sending = false; this.armed = null; cx.notify(); if (ok) shut(); });
        }).child(div().size(7).flex_none().bg(this.armed === it.id + i ? C.ink : C.lime)).child(div().flex_1().min_w(0).text_size(12).child(o)).child(rich(this.armed === it.id + i ? (this.sending ? "SENDING…" : "CLICK AGAIN TO SEND") : "CHOOSE {chevron-right}", 9.5).flex_none().font_bold()))))
      .when(Boolean(it.related), el => el.child(head("RELATED")).child(h_flex().child(btn("rel", `TRACKER ${it.related}`, () => open("kanban"), {}))))
      .child(head("HISTORY")).child(history(it.history.map(h => ({ stamp: stamp(h.at), text: h.text })))),
      v_flex().flex_none().px(20).py(11).gap(8).border_t(1.5).border_color(C.white)
        .child(h_flex().w_full().gap(7).items_center().child(mono(`SEND TO ${who().toUpperCase()} · ${it.id.toUpperCase()}`, 10).font_bold().text_color(C.lime)).child(mono(it.sent_at ? `last sent ${stamp(it.sent_at)}` : "never sent", 10).text_color(t.muted)).child(div().flex_1())
          .child(btn("done", "{check} DONE", (_e, cx) => cx.spawn(() => act("inbox", ["done", "--", it.id])), { color: C.green, small: true })).child(btn("drop", "{x} DROP", (_e, cx) => cx.spawn(() => act("inbox", ["drop", "--", it.id])), { small: true })))
        .child(this.composer.render("inbox"))];
  }
  render() {
    const all = store.snap.inbox, it = this.current(), asks = all.filter(i => i.type === "decision").length, today = all.filter(i => i.created.slice(0, 10) === dayKey(new Date())).length;
    const filters = [["all", "ALL", all.length], ...Object.entries(TYPE).map(([k, [m, n]]) => [k, `{${m}} ${n}`, all.filter(i => i.type === k).length]).filter(x => x[2])];
    return sheet(asks || !all.length ? C.orange : C.cyan, "INBOX", asks ? "Something needs your decision {pickaxe}" : all.length ? `${plural(all.length, "thing")} waiting for a response {eye}` : "Inbox is clear. Time for coffee {coffee}", [...store.snap.adapters.filter(a => a.enabled).map(a => a.error ? `${a.title} failed: ${a.error}` : `${a.title} ${store.pulling ? "fetching…" : stamp(a.at)}`), `Things to answer, review, decide, do · up/down arrows to select · write below, send to ${who()}`].join(" · "),
      [stat("OPEN", all.length, C.lime), stat("TODAY", today), ...(store.snap.adapters.some(a => a.enabled) ? [btn("pull", store.pulling ? "…" : "{refresh}", (_e, cx) => cx.spawn(() => refreshAdapters(false)))] : []), btn("new", "{plus} NEW", () => open("capture", {}, { width: 480, height: 178 }), { solid: C.lime })],
      split(370, v_flex().size_full().min_h(0).child(h_flex().flex_none().flex_wrap().p(10).gap(6).border_b(1.5).border_color(C.grey).children(filters.map(([k, n, c]) => btn(`f-${k}`, `${n} ${c}`, (_e, cx) => { this.filter = k; cx.notify(); }, { solid: this.filter === k ? C.lime : null, small: true }))))
        .child(v_flex().id("in-list").flex_1().min_h(0).p(10).overflow_y_scrollbar().mode("hover").children(this.rows().map(i => this.row(i, (_e, cx) => { this.at = i.id; this.armed = null; cx.notify(); })))
          .when(!all.length, el => el.child(mono(`Empty. ${who()} hasn't left anything here yet.`, 10).text_color(theme().muted)))),
      it ? v_flex().size_full().min_h(0).children(this.detail(it)) : empty("Inbox is clear {coffee}", "Nothing is waiting for a response.")));
  }
}

export class CaptureView {
  constructor(_p, cx) {
    this.input = InputState.new({ placeholder: "e.g. reply to Andi about PR 760 tomorrow" });
    this.input.on("submit", (_e, cx) => this.save(cx)); this.input.focus(); cx.timer.after(300, () => this.input.focus());
  }
  save(cx) {
    const text = this.input.value().trim(); if (!text || this.busy) return;
    this.busy = true; cx.notify();
    const id = props().overlay;
    cx.spawn(async cx => { const ok = await act("inbox", ["capture", ...(this.urgent ? ["--urgent"] : []), ...(this.only ? ["--note-only"] : []), "--", text], this.only ? "Noted" : `Noted, ${who()} is completing it`); this.busy = false; if (ok) closeOverlay(id); else cx.notify(); });
  }
  render() {
    const t = theme();
    const tick = (id, name) => h_flex().id(`c-${id}`).gap(6).items_center().cursor_pointer().on_click((_e, cx) => { this[id] = !this[id]; cx.notify(); }).child(div().size(11).border(1.5).border_color(C.lime).when(Boolean(this[id]), el => el.bg(C.lime))).child(mono(name, 10));
    return slab(C.lime, v_flex().size_full().p(16).gap(12).child(h_flex().w_full().items_center().child(div().flex_1().child(rich("What to note? {note}", 15, null).font_bold())).child(mono("goes to the Inbox", 9.5).text_color(t.muted)))
      .child(Input.new(this.input).h(34).px(10).border(1.5).border_color(C.lime).bg(t.background).text_size(12.5).text_color(t.foreground))
      .child(h_flex().gap(16).child(tick("urgent", "urgent")).child(tick("only", `just a note (don't ask ${who()})`)))
      .child(h_flex().w_full().items_center().child(mono("Enter saves · Esc cancels", 9.5).flex_1().text_color(t.muted)).child(btn("save", this.busy ? "SENDING…" : "SAVE {enter}", (_e, cx) => this.save(cx), { solid: C.lime }))), { border: C.white, bg: t.chrome, id: "capture" }).size_full();
  }
}

// The coordinator's name; scripts/name.py renames the tab and the running session too.
export class NameView {
  constructor(_p, cx) {
    this.input = InputState.new({ placeholder: `now ${who()}, e.g. Siti` });
    this.input.on("submit", (_e, cx) => this.save(cx)); this.input.focus(); cx.timer.after(300, () => this.input.focus());
  }
  save(cx) {
    const text = this.input.value().trim(); if (!text || this.busy) return;
    this.busy = true; cx.notify();
    const id = props().overlay;
    cx.spawn(async cx => { const ok = await act("name", ["set", "--", text], "Name changed"); this.busy = false; if (ok) closeOverlay(id); else cx.notify(); });
  }
  render() {
    const t = theme();
    return slab(C.lime, v_flex().size_full().p(16).gap(12).child(div().text_size(15).font_bold().child("Rename the coordinator"))
      .child(Input.new(this.input).h(34).px(10).border(1.5).border_color(C.lime).bg(t.background).text_size(12.5).text_color(t.foreground))
      .child(h_flex().w_full().items_center().child(mono("Enter saves · Esc cancels", 9.5).flex_1().text_color(t.muted)).child(btn("save", this.busy ? "RENAMING…" : "SAVE {enter}", (_e, cx) => this.save(cx), { solid: C.lime }))), { border: C.white, bg: t.chrome, id: "name" }).size_full();
  }
}
