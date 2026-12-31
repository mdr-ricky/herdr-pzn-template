// Rani: tab bar, explorer, board and overlays of the coordinator setup. props().view picks the part.
import { View, div } from "gpui-kit";
import { closeOverlay, props, shared, theme } from "herdr";
import { store } from "./data.js";
import { TabsView, SideView } from "./chrome.js";
import { PanelView } from "./panel.js";
import { InboxView, CaptureView, NameView } from "./inbox.js";
import { ForgeView } from "./forge.js";
import { KanbanView, SessionView } from "./kanban.js";
import { SummaryView } from "./summary.js";

const VIEWS = { tabs: TabsView, side: SideView, panel: PanelView, inbox: InboxView, capture: CaptureView, name: NameView, prs: ForgeView, issues: ForgeView, kanban: KanbanView, summary: SummaryView, session: SessionView };

export default class Rani extends View {
  init(_props, cx) {
    const p = props() ?? {};
    this.part = new (VIEWS[p.view] ?? PanelView)(p, cx);
    if (p.overlay) { this.focus = cx.focus_handle(); this.focus.focus(); }
  }
  async close() { store.small.delete(props()?.overlay); if (store.open?.id === props()?.overlay) store.open = null; }
  render(cx) {
    shared("rani.rev"); // redraw when the data changes
    const body = this.part.render(cx);
    if (!this.focus) return body;
    return div().id("rani-overlay").size_full().track_focus(this.focus).text_color(theme().foreground).on_key_down((e, cx) => {
      if (e.key === "escape") closeOverlay(props().overlay);
      else if (!this.part.key?.(e, cx)) return;
      cx.stop_propagation(); cx.notify();
    }).child(body);
  }
}
