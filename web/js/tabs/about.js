// About tab, loaded on first open (dynamic import from app.js).
import { api } from "../api.js";
import { h, clear } from "../dom.js";
import { t } from "../i18n.js";
import { failed } from "../views.js";

/** Render data versions and the published evaluation. */
export async function renderAbout(metaEl, evalEl) {
  try {
    const m = await api.meta();
    const stat = (label, value, cls = "") => h("div", {}, h("dt", {}, label), h("dd", { class: cls }, value));
    clear(metaEl).append(
      h(
        "dl",
        { class: "stats" },
        stat(
          t("ui.about.coverage"),
          t("ui.about.coverage_v", {
            signals: m.counts.signals,
            url: m.counts.url_rules,
            brands: m.counts.brands,
            playbooks: m.playbooks,
          }),
        ),
        stat(t("ui.about.verified"), m.resources_last_verified),
        stat(t("ui.about.engine"), m.engine_version, "mono"),
        stat(t("ui.about.data"), m.data_version, "mono"),
      ),
    );
    clear(evalEl);
    const ev = m.evaluation;
    evalEl.append(h("h2", {}, t("ui.about.eval_h")));
    if (!ev) {
      evalEl.append(h("p", { class: "muted" }, t("ui.about.eval_none")));
      return;
    }
    const pct = (v) => `${(v * 100).toFixed(1)}%`;
    evalEl.append(
      h(
        "p",
        { class: "muted" },
        t("ui.about.eval_lede", { n: (ev.heldout3 || ev.heldout2).n, date: ev.generated }),
      ),
      h(
        "div",
        { class: "table-wrap" },
        h(
          "table",
          {},
          h(
            "thead",
            {},
            h(
              "tr",
              {},
              h("th", { scope: "col" }, t("ui.about.eval_set")),
              h("th", { scope: "col", class: "num" }, "n"),
              h("th", { scope: "col", class: "num" }, t("ui.about.precision")),
              h("th", { scope: "col", class: "num" }, t("ui.about.recall")),
              h("th", { scope: "col", class: "num" }, t("ui.about.false_alarm")),
            ),
          ),
          h(
            "tbody",
            {},
            ["heldout3", "heldout2", "heldout", "tuning"]
              .filter((k) => ev[k])
              .map((k) =>
                h(
                  "tr",
                  {},
                  h("th", { scope: "row" }, t(`ui.about.set_${k}`)),
                  h("td", { class: "num" }, ev[k].n),
                  h("td", { class: "num" }, pct(ev[k].precision)),
                  h("td", { class: "num" }, pct(ev[k].recall)),
                  h("td", { class: "num" }, pct(ev[k].false_alarm_rate)),
                ),
              ),
          ),
        ),
      ),
      ev.p95_ms !== undefined
        ? h("p", { class: "small muted" }, t("ui.about.latency", { ms: Math.round(ev.p95_ms) }))
        : null,
    );
  } catch {
    clear(metaEl).append(failed());
  }
}
