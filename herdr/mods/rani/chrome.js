import { div, image, svg } from "gpui-kit";
import { h_flex, v_flex } from "gpui-base";
import { checking, layout, nextCommand, openOverlay, panes, run, settings, shared, setShared, spaces, theme, window } from "herdr";
import { act, agentOf, ago, decisions, itemIn, itemOf, live, liveCount, me, openItems, poll, profileOfSpace, several, shownRoot, store, switchBy, tilde, waitingElsewhere } from "./data.js";
import { C, chip, icon, mono, next, phase, status, stop } from "./ui.js";
import { closeAll, open, openSession } from "./frame.js";
import { findNode, toggleSidebar } from "./sidebar.js";

const programIcon = (p, size = 14) => p?.icon ? (p.tint ? svg(p.icon).size(size).flex_none().text_color(theme().muted) : image(p.icon).size(size).flex_none()) : svg("mods/rani/icons/terminal.svg").size(size).flex_none().text_color(theme().dim);

export class TabsView {
  constructor(_p, cx) {
    if (checking()) return;
    poll(cx);
    // `rani.inbox`, `rani.prs`, ... from the palette, keys.json or `herdr-app do`.
    cx.spawn(async cx => { for (;;) { const c = await nextCommand(); if (c === "profile" || c === "profile-next") switchBy(1); else if (c === "profile-prev") switchBy(-1); else if (c === "restore") act("name", ["restore"], "Asked the session to take its name back"); else if (c === "capture") open("capture", {}, { width: 480, height: 178 }); else if (c === "name") open("name", {}, { width: 420, height: 150 }); else if (c === "session") { const it = itemOf(spaces().find(s => s.active)?.tabs.find(x => x.active)?.name ?? ""); if (it) openSession(it.id); } else if (["inbox", "prs", "issues", "kanban", "summary"].includes(c)) open(c); cx.notify(); } });
  }

  nav(id, name, glyph, on, active, badge) {
    const t = theme();
    const words = (this.width ?? 1200) > 820;
    return h_flex().id(`nav-${id}`).h(27).px(7).gap(5).flex_none().items_center().text_size(12).cursor_pointer()
      .bg(active ? t.selected : "#00000000").text_color(active ? t.foreground : t.muted).hover(s => s.bg(t.hover).text_color(t.foreground))
      .accessibility_label(name).tooltip(name).on_mouse_down("left", stop).on_click(on).child(icon(glyph, 13)).when(words, el => el.child(name))
      .when(Boolean(badge), el => el.child(h_flex().h(15).min_w(15).px(4).rounded(8).items_center().justify_center().bg(C.lime).text_color(C.ink).text_size(9.5).font_bold().child(String(badge))));
  }

  panel(id) {
    const root = layout(), node = findNode(root, "panel"), body = findNode(root, "panel-body");
    const on = Boolean(node && !node.hidden && body?.active === id);
    return [on, () => { if (on) run("layout.hide", { id: "panel" }); else { run("layout.select", { stack: "panel-body", child: id }); run("layout.show", { id: "panel" }); } }];
  }

  render(cx) {
    const now = shownRoot();
    if (this.shown && this.shown !== now) cx.timer.after(0, closeAll);
    this.shown = now;
    const t = theme(), w = window(), root = layout(), side = findNode(root, "sidebar");
    const tab = spaces().find(s => s.active)?.tabs.find(x => x.active);
    const mine = panes().filter(p => p.tab === tab?.id), lead = mine.find(p => p.program?.agent) ?? mine[0];
    const agent = agentOf(tab), item = tab && itemOf(tab.name), o = store.open?.view;
    const lights = w?.platform === "macos" && !w.fullscreen ? Math.max(0, 80 / settings().zoom - (side?.hidden ? 0 : side?.size?.px ?? 0)) : 0;
    const nav = (view, name, glyph, badge) => this.nav(view, name, glyph, () => open(view), o === view, badge);
    const pan = (id, name, glyph) => { const [on, go] = this.panel(id); return this.nav(id, name, glyph, go, on); };
    const f = store.snap.forge;
    return h_flex().id("rani-tabs").size_full().min_w(0).pl(Math.max(10, lights)).pr(10).gap(6).items_center()
      .on_size_change(({ width }, cx) => {
        const z = settings().zoom; this.width = width / z;
        store.size.width = this.width + (side?.hidden ? 0 : side?.size?.px ?? 0); cx.notify();
      })
      .when(Boolean(side?.hidden), el => el.child(div().id("show-side").text_color(t.muted).on_mouse_down("left", stop).on_click(toggleSidebar).child(icon("sidebar", 15))))
      .when(Boolean(tab), el => el.child(h_flex().h(30).px(11).gap(7).flex_none().max_w(190).items_center().bg(t.background).text_size(12).font_medium()
        .on_mouse_down("left", stop).id("tab-now").on_click(() => {}).child(programIcon(lead?.program)).child(div().min_w(0).truncate().child(tab.named ? tab.name : lead?.program?.name ?? tab.name))
        .when(agent?.status === "working", x => x.child(svg("mods/rani/icons/spinner.svg").size(11).text_color(C.purple).spin(900)))))
      .child(h_flex().id("tab-new").size(24).flex_none().items_center().justify_center().text_color(t.muted).hover(s => s.bg(t.hover)).tooltip("New tab").on_mouse_down("left", stop)
        .on_click(() => openOverlay({ mod: "new-menu", kind: "popup", width: 250, height: 512 })).child(icon("plus", 14)))
      .child(h_flex().flex_1().min_w(0).gap(6).items_center().overflow_hidden().text_size(12)
        .child(div().min_w(0).truncate().child(item ? item.title : `${lead?.program?.name ?? ""} · ${tilde(lead?.cwd)}`))
        .when(Boolean(item), el => el.child(phase(item))).when(Boolean(agent), el => el.child(status(agent.status)).child(mono(ago(agent.since), 10).flex_none().text_color(t.muted)))
        .when(Boolean(item?.next), el => el.child(next(item.next, 11, t.muted).flex_1().truncate())))
      .when(several(), el => el.child(this.nav("profile", me().name, "layers", () => switchBy(1), false, waitingElsewhere())))
      .child(nav("inbox", "Inbox", "inbox", store.snap.inbox.length)).child(nav("prs", "PRs", "pr", f.review)).child(nav("issues", "Issues", "issue"))
      .child(nav("kanban", "Kanban", "kanban")).child(nav("summary", "Summary", "chart"))
      .child(pan("files", "Files", "file")).child(pan("changes", "Changes", "changes")).child(pan("worker", "Worker", "worker"));
  }
}

export class SideView {
  folded() { return shared("rani.folded") ?? {}; }
  row(space, tab) {
    const t = theme(), item = itemIn(space, tab), agent = agentOf(tab);
    const pane = panes().find(p => p.tab === tab.id), here = space.active && tab.active;
    const st = agent?.status, ask = item?.status === "needs_decision";
    const name = tab.name.replace(/^w-/, ""), dot = { working: C.purple, blocked: C.orange, done: C.green }[st];
    return v_flex().id(`t-${tab.id}`).w_full().pl(9).pr(8).py(6).gap(4).border_l(2).border_color(here || ask ? C.lime : "#00000000").bg(here ? t.selected : "#00000000")
      .cursor_pointer().hover(s => s.bg(here ? t.selected : t.hover)).on_click(() => { run("space.select", { id: space.id }); run("tab.select", { id: tab.id }); })
      .on_mouse_down("right", (_e, cx) => { cx.stop_propagation(); openOverlay({ mod: "menu", kind: "popup", width: 200, props: { tab: "tab", target: { id: tab.id, space: space.id } } }); })
      .child(h_flex().w_full().gap(6).items_center().child(programIcon(agent?.program ?? pane?.program, 12))
        .child(div().flex_1().min_w(0).truncate().text_size(12).font_semibold().text_color(here ? C.lime : t.foreground).child(name))
        .when(here, el => el.child(chip("HERE", C.lime, true))).child(mono(ago(agent?.since ?? tab.changed_at), 9.5).flex_none().text_color(t.muted))
        .child(st === "working" ? svg("mods/rani/icons/spinner.svg").size(10).flex_none().text_color(C.purple).spin(900)
          : div().size(7).flex_none().rounded(4).when(Boolean(dot), el => el.bg(dot)).when(!dot, el => el.border(1.5).border_color(t.dim))))
      .child(div().pl(18).w_full().text_size(11).line_height("15px").text_color(t.muted).child(item?.title ?? `${agent?.program?.name ?? pane?.program?.name ?? "Terminal"} · ${tilde(pane?.cwd).split("/").slice(-2).join("/")}`))
      .when(Boolean(item || agent), el => el.child(h_flex().pl(18).gap(4).items_center().when(Boolean(item), x => x.child(phase(item))).when(Boolean(agent), x => x.child(status(st)))
        .when(ask, x => x.child(chip("DECIDE", C.lime, true))).when(Boolean(item?.ref), x => x.child(mono(item.ref, 9.5).text_color(t.muted)))))
      .when(Boolean(item?.next), el => el.child(div().pl(18).w_full().child(next(item.next, 10.5, t.dim).truncate())));
  }
  render() {
    const t = theme(), folded = this.folded(), blocked = openItems().filter(i => live(i) === "blocked").length, asks = decisions().length;
    const all = [...spaces()].sort((a, b) => Boolean(profileOfSpace(b)) - Boolean(profileOfSpace(a)));
    const allFolded = all.every(s => folded[s.id]);
    const small = (id, glyph, tip, on) => div().id(id).p(3).text_color(t.muted).hover(s => s.text_color(t.foreground)).cursor_pointer().tooltip(tip).on_click(on).child(icon(glyph, 11));
    return v_flex().id("rani-side").size_full().min_h(0).on_size_change(({ height }) => { store.size.height = height / settings().zoom + 78; })
      .child(h_flex().h(28).flex_none().px(9).gap(6).items_center().child(div().flex_1().text_size(10.5).font_bold().text_color(t.muted).child("EXPLORER"))
        .when(blocked + asks > 0, el => el.child(mono(`BLOCKED ${blocked} ·`, 9.5).font_bold().text_color(blocked ? C.orange : t.muted)).child(mono(`DECIDE ${asks}`, 9.5).font_bold().text_color(asks ? C.orange : t.muted)))
        .child(small("fold-all", "minus", allFolded ? "Expand all" : "Collapse all", () => setShared("rani.folded", allFolded ? {} : Object.fromEntries(all.map(s => [s.id, true])))))
        .child(small("add-space", "plus", "New space", () => run("space.new"))))
      .child(v_flex().id("rani-list").flex_1().min_h(0).px(4).pb(8).overflow_y_scrollbar().mode("hover").children(all.map(s => v_flex().w_full().mb(3)
        .child(h_flex().id(`s-${s.id}`).h(25).px(6).gap(7).items_center().bg(t.hover).cursor_pointer().on_click(() => setShared("rani.folded", { ...folded, [s.id]: !folded[s.id] }))
          .on_mouse_down("right", (_e, cx) => { cx.stop_propagation(); openOverlay({ mod: "menu", kind: "popup", width: 200, props: { tab: "space", target: { id: s.id } } }); })
          .child(icon(folded[s.id] ? "chevron-right" : "chevron-down", 10)).child(div().size(9).rounded(2).bg(profileOfSpace(s) ? "#ffc93d" : t.dim))
          .child(div().flex_1().min_w(0).truncate().text_size(12).font_bold().child(s.name)).child(mono(s.tabs.length, 9.5).text_color(t.muted)))
        .when(!folded[s.id], el => el.children(s.tabs.map(x => this.row(s, x)))))));
  }
}
