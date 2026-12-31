import { div } from "gpui-kit";
import { h_flex, v_flex } from "gpui-base";
import { theme } from "herdr";
import { dayKey, money, openItems, pad, plural, reload, stamp, store } from "./data.js";
import { C, btn, chip, label, mono, slab } from "./ui.js";
import { sheet } from "./frame.js";

const MONTH = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const sum = (rows, k) => rows.reduce((a, r) => a + (r[k] ?? 0), 0);

export class SummaryView {
  constructor() { this.days = 7; }
  bars(rows, keys, h, labels) {
    const t = theme(), max = Math.max(...rows.flatMap(r => keys.map(([k]) => r[k] ?? 0)), 0);
    return v_flex().w_full().gap(5).child(h_flex().w_full().h(h).gap(2).items_end().border_b(1).border_color(t.border).children(rows.map(r => h_flex().flex_1().h(h).items_end().gap(1)
      .children(keys.map(([k, c]) => div().flex_1().h(max && r[k] ? Math.max(2, (r[k] / max) * h) : 0).bg(c))))))
      .when(labels, el => el.child(h_flex().w_full().gap(2).children(rows.map((r, i) => div().flex_1().min_w(0).text_center().child(mono(rows.length > 14 && i % 3 ? "" : r.day, 9).text_color(t.muted))))));
  }
  render() {
    const t = theme(), s = store.snap, now = new Date();
    const rows = Array.from({ length: this.days }, (_, i) => { const d = new Date(now.getFullYear(), now.getMonth(), now.getDate() - this.days + 1 + i), k = dayKey(d); return { d, day: pad(d.getDate()), ...(s.stats[k] ?? {}), review: s.forge.daily[k]?.review }; });
    const f = d => `${d.getDate()} ${MONTH[d.getMonth()]}`, cost = sum(rows, "cost"), first = Object.keys(s.stats).sort()[0];
    const tile = (color, name, big, sub, key) => slab(color, v_flex().p(10).gap(6).child(label(name)).child(div().text_size(20).font_bold().text_color(color).child(String(big))).child(mono(sub, 9.5).truncate()).child(this.bars(rows, [[key, color]], 22, false)), { border: C.white, id: `k-${name}` }).flex_1().min_w(0);
    const chart = (color, name, right, keys, grow = 1) => slab(color, v_flex().p(12).gap(9).child(h_flex().w_full().gap(7).items_center().child(div().size(9).bg(color)).child(div().flex_1().text_size(13).font_bold().child(name)).child(mono(right, 9.5).text_color(t.muted)))
      .child(h_flex().gap(10).children(keys.filter(k => k[2]).map(([, c, n]) => h_flex().gap(4).items_center().child(div().size(7).bg(c)).child(mono(n, 9.5).text_color(t.muted))))).child(this.bars(rows, keys, 105, true)), { border: C.white, id: `g-${name}` }).flex_grow(grow).flex_basis(0).min_w(0);
    const list = (color, name, items) => slab(color, v_flex().p(12).gap(7).child(h_flex().gap(7).items_center().child(div().size(9).bg(color)).child(div().text_size(13).font_bold().child(name))).children(items.length ? items.map(([a, b], i) => h_flex().w_full().gap(8).child(mono(i + 1, 10).text_color(t.dim)).child(mono(a, 10).flex_1().min_w(0).truncate()).child(mono(b, 10).font_bold())) : [mono("No data yet.", 10).text_color(t.muted)]), { border: C.white, id: `l-${name}` }).flex_1().min_w(0);
    const dear = s.items.filter(i => i.usage).sort((a, b) => b.usage.cost - a.usage.cost).slice(0, 5).map(i => [i.id, money(i.usage.cost)]);
    const old = [...openItems()].sort((a, b) => a.created.localeCompare(b.created)).slice(0, 5).map(i => [i.id, `${((Date.now() - Date.parse(i.created)) / 86400000).toFixed(1)} days`]);
    const seg = n => btn(`d-${n}`, `${n} DAYS`, (_e, cx) => { this.days = n; cx.notify(); }, { solid: this.days === n ? C.lime : null });
    return sheet(C.cyan, "SUMMARY", `${f(rows[0].d)} – ${f(rows.at(-1).d)}`, `counted ${stamp(s.at)} · data since ${first ?? "today"} · cost = at API prices, not a bill`, [seg(7), seg(14), seg(30), btn("sr", "{refresh}", (_e, cx) => cx.spawn(reload))],
      v_flex().id("summary").flex_1().min_h(0).p(14).gap(12).overflow_y_scrollbar().mode("hover")
        .child(h_flex().w_full().gap(10).items_stretch().child(tile(C.pink, "CLAUDE COST", money(cost), `average ${money(cost / this.days)}/day`, "cost")).child(tile(C.lime, "ITEMS DONE", sum(rows, "items_done"), `${sum(rows, "items_in")} added`, "items_done")).child(tile(C.purple, "WORKERS STARTED", sum(rows, "workers"), plural(openItems().length, "open item"), "workers"))
          .child(tile(C.orange, "PERMISSION PROMPTS", sum(rows, "izin"), "from the hook", "izin")).child(tile(C.cyan, "INBOX IN / DONE", `${sum(rows, "inbox_in")} / ${sum(rows, "inbox_done")}`, `${s.inbox.length} open`, "inbox_in")).child(tile(C.pink, "PRS TO REVIEW", s.forge.review ?? 0, `my PRs ${s.forge.mine ?? 0}`, "review")))
        .child(h_flex().w_full().gap(12).items_stretch().child(chart(C.pink, "Cost per day", `total ${money(cost)}`, [["cost", C.pink, "Claude"]], 3)).child(chart(C.lime, "Items added vs done", `${sum(rows, "items_in")} added · ${sum(rows, "items_done")} done`, [["items_in", C.purple, "added"], ["items_done", C.lime, "done"]], 2)))
        .child(h_flex().w_full().gap(12).items_stretch().child(chart(C.cyan, "Inbox", "", [["inbox_in", C.cyan, "in"], ["inbox_done", C.green, "done"]])).child(chart(C.orange, "Permission prompts per day", plural(sum(rows, "izin"), "prompt"), [["izin", C.orange, "prompts"]])))
        .child(h_flex().w_full().gap(12).items_stretch().child(list(C.pink, "Most expensive items", dear)).child(list(C.purple, "Open the longest", old)).child(list(C.orange, "Busiest repos (issues)", s.forge.repos.map(([a, b]) => [a, b])))));
  }
}
