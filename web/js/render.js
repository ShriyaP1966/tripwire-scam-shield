// Renders an analysis result. Every value shown comes from the API response for the user's own input.
import { h, s, clear, copyText, toast } from "./dom.js";
import { t } from "./i18n.js";
import { buildFamilyCard } from "./share.js";

const ARC = Math.PI * 80;
const RISKY = new Set(["likely_scam", "suspicious"]);

/** Icon for a verdict band, so the verdict is never shown by colour alone. @param {string} band */
export function bandIcon(band) {
  const common = {
    viewBox: "0 0 24 24",
    "aria-hidden": "true",
    focusable: "false",
    fill: "none",
    stroke: "currentColor",
    "stroke-width": "2.2",
    "stroke-linecap": "round",
    "stroke-linejoin": "round",
  };
  if (band === "likely_scam")
    return s(
      "svg",
      common,
      s("path", { d: "M7.9 2h8.2L22 7.9v8.2L16.1 22H7.9L2 16.1V7.9z" }),
      s("path", { d: "M12 7v6M12 17h.01" }),
    );
  if (band === "suspicious")
    return s("svg", common, s("path", { d: "M12 3 2 21h20z" }), s("path", { d: "M12 10v4M12 18h.01" }));
  if (band === "no_strong_signs")
    return s("svg", common, s("circle", { cx: 12, cy: 12, r: 10 }), s("path", { d: "m7.5 12.5 3 3 6-6.5" }));
  return s(
    "svg",
    common,
    s("circle", { cx: 12, cy: 12, r: 10 }),
    s("path", { d: "M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.7.3-1 .9-1 1.7M12 17h.01" }),
  );
}

/**
 * The risk gauge, with an aria-label giving the score and band in words.
 * @param {number} score 1-99
 * @param {string} band
 * @returns {SVGElement}
 */
export function gauge(score, band) {
  const arc = s("path", {
    class: "arc",
    d: "M20 100 A80 80 0 0 1 180 100",
    "stroke-width": 18,
    fill: "none",
    stroke: "currentColor",
    "stroke-linecap": "round",
    "stroke-dasharray": ARC,
    "stroke-dashoffset": ARC,
  });
  const svg = s(
    "svg",
    {
      class: `gauge g-${band}`,
      viewBox: "0 0 200 118",
      role: "img",
      "aria-label": t("ui.result.gauge_aria", { score, band: t(`band.${band}`) }),
    },
    s("path", {
      class: "track",
      d: "M20 100 A80 80 0 0 1 180 100",
      "stroke-width": 18,
      fill: "none",
      "stroke-linecap": "round",
    }),
    arc,
    s("text", { class: "score", x: 100, y: 92, "text-anchor": "middle" }, String(score)),
    s("text", { class: "of", x: 100, y: 112, "text-anchor": "middle" }, t("ui.result.risk_of_100")),
  );
  requestAnimationFrame(() =>
    requestAnimationFrame(() => arc.setAttribute("stroke-dashoffset", String(ARC * (1 - score / 100)))),
  );
  return svg;
}

// ---- highlighted message -------------------------------------------------------------------------
const KIND_RANK = { guard: 4, url: 3, email: 3, signal: 2, context: 1, counter: 0 };

/**
 * The user's own message with each flagged span wrapped in a focusable mark.
 * @param {string} text Original message.
 * @param {Array<{start:number,end:number,kind:string,ref:string,label:string}>} evidence
 * @param {HTMLElement} detailEl Where the reason for the focused flag is shown.
 * @returns {{box: HTMLElement, count: number}}
 */
export function highlighted(text, evidence, detailEl) {
  const cuts = new Set([0, text.length]);
  const spans = evidence.filter((e) => e.end > e.start && e.start >= 0 && e.end <= text.length);
  for (const e of spans) {
    cuts.add(e.start);
    cuts.add(e.end);
  }
  const points = [...cuts].sort((a, b) => a - b);
  const box = h("div", { class: "message", role: "group", "aria-label": t("ui.result.message_aria") });
  let n = 0;
  for (let i = 0; i < points.length - 1; i++) {
    const a = points[i],
      b = points[i + 1];
    const chunk = text.slice(a, b);
    const covering = spans.filter((e) => e.start <= a && e.end >= b);
    if (!covering.length) {
      box.append(document.createTextNode(chunk));
      continue;
    }
    covering.sort((x, y) => (KIND_RANK[y.kind] ?? 0) - (KIND_RANK[x.kind] ?? 0));
    const top = covering[0];
    const labels = [...new Set(covering.map((e) => e.label))];
    const descr = labels.join(" · ");
    n += 1;
    const strong = top.kind === "signal" && /^signal:(cred|pay|ra|thr\.digital)/.test(top.ref) ? "1" : null;
    const mark = h(
      "mark",
      {
        tabindex: "0",
        "data-kind": top.kind,
        "data-strong": strong,
        title: descr,
        "aria-label": `${chunk}: ${descr}`,
      },
      chunk,
    );
    const show = () => {
      for (const m of box.querySelectorAll("mark.active")) m.classList.remove("active");
      mark.classList.add("active");
      detailEl.textContent = descr;
    };
    mark.addEventListener("click", show);
    mark.addEventListener("focus", show);
    box.append(mark);
  }
  return { box, count: n };
}

// ---- sections ------------------------------------------------------------------------------------
/** One helpline or portal line with its link and verification date. */
export function resourceLine(r) {
  const parts = [h("strong", {}, r.name), " "];
  if (r.kind === "phone") parts.push(h("a", { href: `tel:${r.value}` }, r.value));
  else if (r.kind === "url")
    parts.push(
      h(
        "a",
        { href: r.value, target: "_blank", rel: "noopener noreferrer" },
        r.value.replace(/^https:\/\//, ""),
      ),
    );
  parts.push(
    h(
      "small",
      {},
      ` ${r.description} `,
      h("a", { href: r.source_url, target: "_blank", rel: "noopener noreferrer" }, t("ui.result.source")),
      ` · ${t("ui.result.verified", { date: r.last_verified })}`,
    ),
  );
  return h("span", { class: "res" }, parts);
}

/**
 * A damage-control plan card.
 * @param {any} plan Plan from the API.
 * @param {{lead?: boolean, checklist?: boolean}} [opts] lead: shown first and styled as an alert.
 */
export function planCard(plan, { lead = false, checklist = false } = {}) {
  const items = plan.steps.map((st, i) => {
    const body = [
      h("span", { class: "when" }, st.when_label),
      h("div", {}, st.text),
      st.resources.map(resourceLine),
    ];
    if (!checklist) return h("li", {}, h("div", {}, body));
    const id = `step-${plan.id}-${i}`;
    return h(
      "li",
      {},
      h(
        "div",
        {},
        h("label", { class: "check", for: id }, h("input", { type: "checkbox", id }), h("span", {}, st.text)),
        h("span", { class: "when" }, st.when_label),
        st.resources.map(resourceLine),
      ),
    );
  });
  const progress = checklist ? h("p", { class: "small muted", "aria-live": "polite" }) : null;
  const card = h(
    "section",
    { class: `card ${lead ? "alert-card" : ""}`, "aria-labelledby": `plan-${plan.id}` },
    lead ? h("p", { class: "eyebrow" }, t("ui.dc.eyebrow")) : null,
    h("h2", { id: `plan-${plan.id}` }, plan.title),
    h("p", { class: "muted" }, plan.time_box),
    h("ol", { class: "steps" }, items),
    progress,
  );
  if (checklist) {
    const update = () => {
      const boxes = card.querySelectorAll("input[type=checkbox]");
      const done = [...boxes].filter((b) => b.checked).length;
      progress.textContent = t("ui.help.progress", { done, total: boxes.length });
    };
    card.addEventListener("change", update);
    update();
  }
  return card;
}

/** The scam-script stepper: current stage lit, next stage marked. */
function stepper(stages, current, matched) {
  return h(
    "ol",
    { class: "stepper", "aria-label": t("ui.pb.stages_aria") },
    stages.map((st, i) => {
      const n = i + 1;
      const cls =
        n === current
          ? "current"
          : n === current + 1
            ? "next"
            : matched.includes(n) || n < current
              ? "done"
              : "";
      const tag = n === current ? t("ui.pb.now") : n === current + 1 ? t("ui.pb.expect_next") : "";
      return h(
        "li",
        { class: cls, "aria-current": n === current ? "step" : null },
        h("span", { class: "node", "aria-hidden": "true" }, String(n)),
        h("span", {}, st.title),
        tag ? h("span", { class: "tag" }, tag) : null,
      );
    }),
  );
}

/** The detected scam script, its stage and the predicted next move. */
function playbookCard(pb, fc) {
  return h(
    "section",
    { class: "card", "aria-labelledby": "pb-match" },
    h(
      "div",
      { class: "card-head" },
      h("h2", { id: "pb-match" }, t("ui.pb.detected", { name: pb.name })),
      h("span", { class: "badge" }, t(`ui.conf.${pb.confidence_level}`)),
    ),
    h("p", { class: "muted" }, pb.summary),
    stepper(pb.stages, pb.current_stage, pb.matched_stages),
    h(
      "p",
      { class: "small muted" },
      t("ui.pb.stage_of", { n: pb.current_stage, total: pb.total_stages, title: fc.current_title }),
    ),
    h(
      "div",
      { class: "forecast" },
      h("p", { class: "eyebrow" }, t("ui.pb.next_move")),
      h("p", { class: "quote" }, fc.next_move),
    ),
    h(
      "div",
      { class: "breaker", style: null },
      h("p", { class: "eyebrow" }, t("ui.pb.breaker")),
      h("p", { class: "quote" }, `“${fc.breaker_question}”`),
      h("p", { class: "small muted" }, fc.breaker_why),
    ),
    pb.alternatives.length
      ? h(
          "p",
          { class: "small muted" },
          t("ui.pb.also_like", { names: pb.alternatives.map((a) => a.name).join(", ") }),
        )
      : null,
  );
}

/** The tactics and counter-evidence behind the verdict. */
function whyCards(r) {
  const items = [];
  if (r.guard.flagged)
    items.push(
      h("li", { class: "why-item guard" }, h("h3", {}, t("guard.label")), h("p", {}, r.guard.label)),
    );
  for (const tac of r.tactics) {
    items.push(
      h(
        "li",
        { class: "why-item" },
        h(
          "span",
          { class: "contrib", title: t("ui.result.contribution") },
          `+${tac.contribution.toFixed(2)}`,
        ),
        h("h3", {}, tac.label),
        h("p", { class: "muted" }, tac.why),
        h(
          "ul",
          {},
          tac.signals.map((x) => h("li", {}, x)),
        ),
      ),
    );
  }
  for (const u of r.url_findings) {
    if (!u.findings.length) continue;
    items.push(
      h(
        "li",
        { class: "why-item" },
        h("h3", {}, t("ui.result.link_check", { host: u.host })),
        h(
          "ul",
          {},
          u.findings.map((f) => h("li", {}, f.label)),
        ),
      ),
    );
  }
  if (r.email_findings.length)
    items.push(
      h(
        "li",
        { class: "why-item" },
        h("h3", {}, t("ui.result.email_check")),
        h(
          "ul",
          {},
          r.email_findings.map((f) => h("li", {}, f.label)),
        ),
      ),
    );
  const counter = r.counter_evidence.filter((c) => c.id.startsWith("counter:"));
  for (const c of counter) {
    items.push(
      h(
        "li",
        { class: "why-item counter" },
        h("h3", {}, t("ui.result.might_be_genuine"), ": ", c.label),
        h("p", { class: "muted" }, c.why),
        c.suppressed ? h("p", { class: "small" }, t(`ui.result.suppressed.${c.suppressed}`)) : null,
      ),
    );
  }
  if (!items.length) items.push(h("li", { class: "why-item counter" }, h("p", {}, t("ui.result.no_flags"))));
  return h(
    "section",
    { class: "card", "aria-labelledby": "why-h" },
    h("h2", { id: "why-h" }, t("ui.result.why")),
    h("ul", { class: "why-list" }, items),
  );
}

/** The ordered action plan. */
function actionCard(r) {
  if (!r.advice.length) return null;
  return h(
    "section",
    { class: "card", "aria-labelledby": "act-h" },
    h(
      "div",
      { class: "card-head" },
      h("h2", { id: "act-h" }, t("ui.result.actions")),
      h(
        "button",
        { class: "btn btn-quiet btn-small no-print", type: "button", onclick: () => window.print() },
        t("ui.result.print"),
      ),
    ),
    h(
      "ol",
      { class: "steps" },
      r.advice.map((a) => h("li", {}, h("div", {}, a.text))),
    ),
    r.playbook ? h("div", {}, r.playbook.resources.map(resourceLine)) : null,
  );
}

/** Ask-back questions and a safe reply. */
function verifierCard(v) {
  const reply = h("p", { class: "quote" }, v.reply);
  return h(
    "section",
    { class: "card", "aria-labelledby": "ver-h" },
    h("h2", { id: "ver-h" }, t("ui.ver.title")),
    h("p", { class: "muted" }, t("ui.ver.lede")),
    h(
      "ol",
      {},
      v.questions.map((q) => h("li", {}, q)),
    ),
    h("p", { class: "eyebrow" }, t("ui.ver.reply")),
    reply,
    h(
      "button",
      {
        class: "btn btn-quiet btn-small",
        type: "button",
        onclick: async () => toast((await copyText(v.reply)) ? t("ui.copied") : t("ui.copy_failed")),
      },
      t("ui.ver.copy"),
    ),
  );
}

/** The family alert card: an image made on this device plus share text. */
function familyCard(r, text) {
  const preview = h("div");
  const include = h("input", { type: "checkbox", id: "fam-include" });
  const status = h("p", { class: "small muted", "aria-live": "polite" });
  let current = null;
  const redraw = async () => {
    current = await buildFamilyCard(r, include.checked ? text : null);
    clear(preview).append(
      h("img", { class: "share-preview", src: current.url, alt: t("ui.fam.alt", { text: current.text }) }),
    );
  };
  include.addEventListener("change", redraw);
  const share = async () => {
    if (!current) return;
    const file = new File([current.blob], "tripwire-alert.png", { type: "image/png" });
    try {
      if (navigator.canShare && navigator.canShare({ files: [file] })) {
        await navigator.share({ files: [file], text: current.text });
        return;
      }
      if (navigator.share) {
        await navigator.share({ text: current.text });
        return;
      }
    } catch {
      /* user cancelled */
    }
    status.textContent = t("ui.fam.no_share");
  };
  const card = h(
    "section",
    { class: "card no-print", "aria-labelledby": "fam-h" },
    h("h2", { id: "fam-h" }, t("ui.fam.title")),
    h("p", { class: "muted" }, t("ui.fam.lede")),
    h("p", { class: "quote" }, r.share_text),
    h("label", { class: "check", for: "fam-include" }, include, h("span", {}, t("ui.fam.include"))),
    preview,
    h(
      "div",
      { class: "row" },
      h("button", { class: "btn", type: "button", onclick: share }, t("ui.fam.share")),
      h(
        "button",
        {
          class: "btn btn-quiet",
          type: "button",
          onclick: async () =>
            toast(
              (await copyText(current ? current.text : r.share_text)) ? t("ui.copied") : t("ui.copy_failed"),
            ),
        },
        t("ui.fam.copy"),
      ),
      h(
        "a",
        {
          class: "btn btn-quiet",
          href: "#",
          onclick: (e) => {
            e.preventDefault();
            if (!current) return;
            const a = h("a", { href: current.url, download: "tripwire-alert.png" });
            document.body.append(a);
            a.click();
            a.parentNode.removeChild(a);
          },
        },
        t("ui.fam.download"),
      ),
      h(
        "a",
        {
          class: "btn btn-quiet",
          target: "_blank",
          rel: "noopener noreferrer",
          href: `https://wa.me/?text=${encodeURIComponent(r.share_text)}`,
        },
        t("ui.fam.whatsapp"),
      ),
    ),
    status,
  );
  redraw();
  return card;
}

// ---- entry ---------------------------------------------------------------------------------------
/**
 * Render a full analysis result.
 * @param {HTMLElement} root
 * @param {any} r Response from POST /api/analyze.
 * @param {string} text The message as the user typed it (for highlighting only).
 */
export function renderResult(root, r, text) {
  clear(root);
  const band = r.verdict.band;
  if (r.damage_control) root.append(planCard(r.damage_control, { lead: true }));

  const heading = h("h2", { id: "result-heading", tabindex: "-1" }, r.verdict.summary);
  root.append(
    h(
      "section",
      { class: `card verdict-card tone-${band}`, "aria-labelledby": "result-heading" },
      h(
        "div",
        { class: "verdict" },
        gauge(r.verdict.score, band),
        h(
          "div",
          {},
          h("span", { class: `band tone-${band}` }, bandIcon(band), r.verdict.label),
          heading,
          h("p", {}, r.verdict.reason),
          h(
            "p",
            { class: "muted" },
            h("strong", {}, t("ui.result.change"), " "),
            r.verdict.what_would_change,
          ),
          h(
            "div",
            { class: "meta-line" },
            h("span", {}, t("ui.result.certainty"), ": ", r.verdict.uncertainty_label),
            h("span", {}, t("ui.result.detected_lang"), ": ", t(`ui.lang.${r.language.detected}`)),
            h("span", {}, t("ui.result.kind"), ": ", t(`ui.kind.${r.kind}`)),
          ),
          h(
            "p",
            { class: "row no-print" },
            h("a", { class: "btn btn-quiet btn-small", href: "#/xray" }, t("ui.result.open_xray")),
          ),
        ),
      ),
    ),
  );

  const detail = h("p", { class: "flag-detail", "aria-live": "polite" }, t("ui.result.tap_flag"));
  const { box, count } = highlighted(text, r.evidence, detail);
  root.append(
    h(
      "section",
      { class: "card", "aria-labelledby": "msg-h" },
      h(
        "div",
        { class: "card-head" },
        h("h2", { id: "msg-h" }, t("ui.result.your_message")),
        h("span", { class: "small muted" }, t("ui.result.flags_count", { n: count })),
      ),
      box,
      h(
        "div",
        { class: "legend" },
        h("span", { class: "l-risk" }, t("ui.legend.risk")),
        h("span", { class: "l-strong" }, t("ui.legend.strong")),
        h("span", { class: "l-counter" }, t("ui.legend.counter")),
      ),
      count ? detail : null,
    ),
  );

  if (r.playbook && r.forecast) root.append(playbookCard(r.playbook, r.forecast));
  root.append(whyCards(r));
  const act = actionCard(r);
  if (act) root.append(act);
  if (r.verifier) root.append(verifierCard(r.verifier));
  if (RISKY.has(band) && r.share_text) root.append(familyCard(r, text));
  return heading;
}
