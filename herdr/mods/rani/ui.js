// The look: square cards with hard offset shadows, mono labels, loud accents.
import { who } from "./data.js";
import { div, svg } from "gpui-kit";
import { h_flex, v_flex, Textarea, TextareaState } from "gpui-base";
import { theme } from "herdr";

export const C = { lime: "#d0ff33", pink: "#ff5fc4", cyan: "#53e2ff", orange: "#ff9f43", purple: "#9383fb", green: "#34d97b", red: "#ff5140", ink: "#16180f", white: "#f4f4ee", grey: "#646460", aqua: "#b6fdf8" };
export const MONO = "JetBrains Mono";
export const mono = (text, size = 10.5) => div().font_family(MONO).text_size(size).child(String(text));
export const label = text => mono(text, 9.5).font_semibold().text_color(theme().muted);
export const icon = (name, size = 14) => svg(`mods/rani/icons/${name}.svg`).size(size).flex_none();
// Text with icons in it: rich("SAVE {enter}"). Only for our own words, not for text other people wrote.
export function rich(text, size = 10.5, family = MONO) {
  const parts = String(text).split(/\{([a-z-]+)\}/);
  const el = div().text_size(size);
  if (family) el.font_family(family);
  if (parts.length === 1) return el.child(text);
  return h_flex().min_w(0).gap(size * 0.45).items_center().text_size(size).when(Boolean(family), x => x.font_family(family))
    .children(parts.map((p, i) => i % 2 ? icon(p, Math.round(size * 1.25)) : p.trim() ? div().min_w(0).truncate().child(p.trim()) : null).filter(Boolean));
}
export const next = (text, size, color) => h_flex().w_full().min_w(0).gap(4).items_start().text_size(size).text_color(color).child(icon("arrow-right", size + 2).mt(2)).child(div().flex_1().min_w(0).child(text));
export const stop = (_e, cx) => cx.stop_propagation();

export const chip = (text, color, solid = false, glyph = null) => h_flex().h(17).px(5).gap(4).flex_none().items_center().border(1).border_color(color)
  .when(solid, el => el.bg(color)).text_color(solid ? C.ink : color).font_family(MONO).text_size(9.5).font_bold().when(Boolean(glyph), el => el.child(icon(glyph, 11))).child(String(text));

// A card whose shadow is a solid slab `off` px down and right.
export function slab(color, body, { off = 4, border = C.grey, bg = theme().raised, id, on, width = 1.5 } = {}) {
  const face = div().relative().w_full().h_full().border(width).border_color(border).bg(bg).child(body);
  let el = div().id(id ?? "slab").relative().pr(off).pb(off).child(div().absolute().top(off).left(off).right(0).bottom(0).bg(color)).child(face);
  if (on) el = el.cursor_pointer().hover(s => s.opacity(0.9)).on_mouse_down("left", stop).on_click(on);
  return el;
}

export function btn(id, text, on, { solid = null, color = null, small = false, glyph = null } = {}) {
  const t = theme();
  return h_flex().id(id).h(small ? 21 : 28).px(small ? 7 : 11).gap(6).flex_none().items_center().justify_center().border(1.5)
    .border_color(solid ?? color ?? C.grey).bg(solid ?? t.raised).text_color(solid ? C.ink : color ?? t.foreground)
    .font_family(MONO).text_size(small ? 9.5 : 10.5).font_bold().cursor_pointer().hover(s => s.opacity(0.82))
    .on_mouse_down("left", stop).on_click(on).when(Boolean(glyph), el => el.child(icon(glyph, 12))).child(rich(text, small ? 9.5 : 10.5));
}

export const heading = (n, text, color = C.pink, extra) => h_flex().w_full().mt(14).mb(8).pb(6).gap(7).items_center().border_b(1.5).border_color(C.grey)
  .child(mono(n, 11).font_bold().text_color(color)).child(mono("/", 11).text_color(theme().dim)).child(rich(text, 12.5, null).font_bold())
  .child(div().flex_1()).when(Boolean(extra), el => el.child(extra));

export const stat = (name, value, color, solid = false) => slab(C.grey, v_flex().px(9).py(5).gap(1)
  .child(mono(name, 9).font_bold().text_color(solid ? C.ink : color ?? theme().muted))
  .child(div().text_size(17).font_bold().text_color(solid ? C.ink : color ?? theme().foreground).child(String(value))), { off: 3, id: `stat-${name}`, bg: solid ? color : theme().raised }).flex_none();

export const bar = (part, color, h = 6) => div().relative().w_full().h(h).bg("#ffffff14").child(div().absolute().left(0).top(0).h(h).w(`${Math.max(0, Math.min(100, part * 100))}%`).bg(color));

export const PHASE = { build: ["BUILD", C.purple], ship: ["SHIP", C.orange] };
export const phase = item => chip(...(PHASE[item.phase] ?? PHASE.build));
export function status(s) {
  if (s === "working") return chip("WORKING", C.purple, true);
  if (s === "blocked") return chip("BLOCKED", C.orange, true);
  if (s === "done") return chip("DONE", C.green);
  if (s === "idle") return chip("IDLE", theme().dim);
  return chip("STOPPED", C.red);
}

export function linkRow(id, l, on) {
  const t = theme();
  return h_flex().id(id).w_full().px(11).py(8).mb(6).gap(10).items_center().border(1.5).border_color(C.grey).bg(t.raised).cursor_pointer().hover(s => s.border_color(C.lime)).on_click(on)
    .child(v_flex().flex_1().min_w(0).gap(3).child(mono(l.label, 11).font_bold().truncate()).child(mono(l.url, 9.5).text_color(t.muted).truncate()))
    .child(rich("OPEN {external}", 10.5).font_bold().text_color(C.lime));
}

export const history = rows => v_flex().w_full().gap(5).children(rows.map((h, i) => h_flex().id(`h-${i}`).w_full().items_start().gap(12)
  .child(mono(h.stamp, 10).w(76).flex_none().text_color(theme().muted)).when(Boolean(h.ev), el => el.child(mono(h.ev, 10).w(62).flex_none().text_color(C.purple)))
  .child(mono(h.text, 10).flex_1().min_w(0))));

// The box that writes to Rani. Enter sends, Shift+Enter breaks the line.
export class Composer {
  constructor(placeholder, send) {
    this.input = TextareaState.new({ placeholder, rows: 2 });
    this.input.on("focus", (_e, cx) => { this.focused = true; cx.notify(); });
    this.input.on("blur", (_e, cx) => { this.focused = false; cx.notify(); });
    this.input.on("submit", (e, cx) => { if (!e?.shift) this.submit(cx); });
    this.send = send;
  }
  submit(cx) {
    const text = this.input.value().trim();
    if (!text || this.busy) return;
    this.busy = true; cx.notify();
    cx.spawn(async cx => { const ok = await this.send(text, cx); this.busy = false; if (ok) this.input.set_value(""); cx.notify(); });
  }
  render(id) {
    const t = theme();
    return h_flex().w_full().gap(10).items_center()
      .child(Textarea.new(this.input).flex_1().min_w(0).h(50).px(10).py(7).border(1.5).border_color(this.focused ? C.lime : C.grey).bg(t.background).text_size(12.5).text_color(t.foreground))
      .child(btn(`${id}-send`, this.busy ? "SENDING…" : `SEND TO ${who().toUpperCase()} {enter}`, (_e, cx) => this.submit(cx), { solid: C.lime }));
  }
}
