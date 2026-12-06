// Evidence X-Ray: the scoring ledger as a waterfall chart plus an equivalent table.
import { h, s, clear } from "./dom.js";
import { t } from "./i18n.js";

const W = 960;
const ROW = 34;
const LABEL_W = 420;
const PAD = 16;

/** Shorten a label for the chart (the table keeps the full text). */
const short = (text, n = 58) => (text.length > n ? `${text.slice(0, n - 1)}…` : text);
/** Format a ledger value with its sign. */
const fmt = (v) => (v > 0 ? `+${v.toFixed(3)}` : v.toFixed(3));

/** Value label beside a bar: right of it when there is room, otherwise left of it, never on top. */
function valueLabel(a, b, y, text, attrs = {}) {
  const fits = b + 70 <= W;
  return s("text", { x: fits ? b + 6 : a - 6, y, "text-anchor": fits ? "start" : "end", ...attrs }, text);
}

/**
 * Render the Evidence X-Ray: a waterfall chart plus the full ledger as a table.
 * @param {HTMLElement} root
 * @param {any} r Response from POST /api/analyze.
 */
export function renderXray(root, r) {
  clear(root);
  if (!r) {
    root.append(
      h(
        "div",
        { class: "card empty" },
        h("p", {}, t("ui.xray.empty")),
        h("a", { class: "btn", href: "#/check" }, t("ui.xray.go_check")),
      ),
    );
    return;
  }
  const lines = r.ledger.filter((l) => !l.suppressed);
  const suppressed = r.ledger.filter((l) => l.suppressed);
  let run = 0;
  const steps = lines.map((l) => {
    const start = run;
    run = +(run + l.value).toFixed(6);
    return { ...l, start, end: run };
  });
  const values = [0, ...steps.flatMap((x) => [x.start, x.end])];
  const min = Math.min(...values) - 0.3;
  const max = Math.max(...values) + 0.3;
  const plotW = W - LABEL_W - PAD * 2;
  const x = (v) => LABEL_W + PAD + ((v - min) / (max - min)) * plotW;
  const height = (steps.length + 1) * ROW + 40;

  const svg = s(
    "svg",
    { class: "waterfall", viewBox: `0 0 ${W} ${height}`, role: "img", "aria-labelledby": "wf-title wf-desc" },
    s("title", { id: "wf-title" }, t("ui.xray.chart_title")),
    s(
      "desc",
      { id: "wf-desc" },
      t("ui.xray.chart_desc", { logit: r.verdict.logit.toFixed(3), score: r.verdict.score }),
    ),
    s("line", { class: "zero", x1: x(0), x2: x(0), y1: 6, y2: height - 30 }),
  );
  steps.forEach((st, i) => {
    const y = 10 + i * ROW;
    const a = x(Math.min(st.start, st.end));
    const b = x(Math.max(st.start, st.end));
    const cls = st.kind === "prior" ? "base" : st.value >= 0 ? "up" : "down";
    svg.append(
      s("text", { x: 0, y: y + 18 }, s("title", {}, st.label), short(st.label)),
      s("rect", { class: cls, x: a, y: y + 4, width: Math.max(2, b - a), height: ROW - 10, rx: 3 }),
      valueLabel(a, b, y + 18, fmt(st.value)),
    );
    if (i < steps.length - 1)
      svg.append(
        s("line", { class: "axis", x1: x(st.end), x2: x(st.end), y1: y + ROW - 6, y2: y + ROW + 4 }),
      );
  });
  const ty = 10 + steps.length * ROW;
  svg.append(
    s("text", { x: 0, y: ty + 18, "font-weight": 700 }, t("ui.xray.total", { score: r.verdict.score })),
    s("rect", {
      class: "total",
      x: x(Math.min(0, run)),
      y: ty + 4,
      width: Math.max(2, Math.abs(x(run) - x(0))),
      height: ROW - 10,
      rx: 3,
    }),
    valueLabel(Math.min(x(run), x(0)), Math.max(x(run), x(0)), ty + 18, fmt(r.verdict.logit), {
      "font-weight": 700,
    }),
    s("text", { x: x(0), y: height - 12, "text-anchor": "middle", class: "small" }, t("ui.xray.zero_axis")),
  );

  const rows = steps.map((st) =>
    h(
      "tr",
      {},
      h("td", {}, st.label),
      h("td", {}, t(`ui.xray.kind.${st.kind}`)),
      h("td", { class: "num" }, fmt(st.value)),
      h("td", { class: "num" }, st.end.toFixed(3)),
    ),
  );
  const supRows = suppressed.map((st) =>
    h(
      "tr",
      {},
      h("td", {}, st.label),
      h("td", {}, t(`ui.result.suppressed.${st.suppressed}`)),
      h("td", { class: "num" }, "0.000"),
      h("td", {}),
    ),
  );

  root.append(
    h(
      "section",
      { class: "card", "aria-labelledby": "wf-h" },
      h(
        "div",
        { class: "card-head" },
        h("h2", { id: "wf-h" }, t("ui.xray.chart_title")),
        h("span", { class: `band tone-${r.verdict.band}` }, r.verdict.label, ` · ${r.verdict.score}/100`),
      ),
      h("p", { class: "muted" }, t("ui.xray.how")),
      svg,
      h(
        "p",
        { class: "legend" },
        h("span", { class: "l-strong" }, t("ui.xray.legend_up")),
        h("span", { class: "l-counter" }, t("ui.xray.legend_down")),
      ),
    ),
    h(
      "section",
      { class: "card", "aria-labelledby": "tbl-h" },
      h("h2", { id: "tbl-h" }, t("ui.xray.table_title")),
      h(
        "div",
        { class: "table-wrap" },
        h(
          "table",
          {},
          h("caption", { class: "sr-only" }, t("ui.xray.table_title")),
          h(
            "thead",
            {},
            h(
              "tr",
              {},
              h("th", { scope: "col" }, t("ui.xray.col.item")),
              h("th", { scope: "col" }, t("ui.xray.col.kind")),
              h("th", { scope: "col", class: "num" }, t("ui.xray.col.value")),
              h("th", { scope: "col", class: "num" }, t("ui.xray.col.running")),
            ),
          ),
          h("tbody", {}, rows, supRows),
          h(
            "tfoot",
            {},
            h(
              "tr",
              {},
              h("th", { scope: "row", colspan: 2 }, t("ui.xray.col.logit")),
              h("td", { class: "num" }, r.verdict.logit.toFixed(3)),
              h("td", { class: "num" }, `${r.verdict.score}/100`),
            ),
          ),
        ),
      ),
      h("p", { class: "small muted" }, t("ui.xray.formula")),
    ),
  );
}
