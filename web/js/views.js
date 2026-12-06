// Playbooks, Already-happened, Practice and About views. All content comes from the API.
import { api } from "./api.js";
import { h, clear } from "./dom.js";
import { t, lang } from "./i18n.js";
import { planCard, bandIcon, highlighted } from "./render.js";

/** Loading placeholder. */
const loading = () => h("p", { class: "status" }, t("ui.loading"));
/** Load-failure message. */
const failed = () => h("p", { class: "status error", role: "alert" }, t("ui.error.load"));

/** Render the scam playbook library. @param {HTMLElement} root */
export async function renderPlaybooks(root) {
  clear(root).append(loading());
  try {
    const list = await api.playbooks(lang());
    clear(root);
    for (const pb of list) {
      root.append(
        h(
          "article",
          { class: "card", "aria-labelledby": `pbl-${pb.id}` },
          h("h2", { id: `pbl-${pb.id}` }, pb.name),
          h("p", { class: "muted" }, pb.summary),
          h("h3", {}, t("ui.pb.stages")),
          h(
            "ol",
            { class: "steps" },
            pb.stages.map((st) =>
              h(
                "li",
                {},
                h("div", {}, h("strong", {}, st.title), h("div", { class: "small muted" }, st.description)),
              ),
            ),
          ),
          h("h3", {}, t("ui.pb.red_flags")),
          h(
            "ul",
            {},
            pb.red_flags.map((f) => h("li", {}, f)),
          ),
          h(
            "div",
            { class: "breaker" },
            h("p", { class: "eyebrow" }, t("ui.pb.breaker")),
            h("p", { class: "quote" }, `“${pb.breaker.question}”`),
            h("p", { class: "small muted" }, pb.breaker.why),
          ),
          h("p", {}, h("strong", {}, t("ui.pb.do_this"), " "), pb.safe_response),
        ),
      );
    }
  } catch {
    clear(root).append(failed());
  }
}

/** Render the "Already happened?" options and the chosen plan with a live checklist. */
export async function renderHelp(options, body, selected) {
  clear(options).append(loading());
  try {
    const plans = await api.plans(lang());
    clear(options);
    const show = (plan, button) => {
      for (const b of options.querySelectorAll("button"))
        b.setAttribute("aria-pressed", String(b === button));
      clear(body).append(planCard(plan, { checklist: true }));
      body.querySelector("h2")?.setAttribute("tabindex", "-1");
      body.querySelector("h2")?.focus();
    };
    for (const plan of plans) {
      const b = h(
        "button",
        { class: "chip", type: "button", "aria-pressed": "false" },
        t(`ui.ctx.already.${plan.id}`),
      );
      b.addEventListener("click", () => show(plan, b));
      options.append(b);
      if (plan.id === selected) show(plan, b);
    }
    if (!selected) clear(body).append(h("p", { class: "card empty" }, t("ui.help.empty")));
  } catch {
    clear(options).append(failed());
  }
}

/** Render the spot-the-scam quiz, scored by the real engine. @param {HTMLElement} root */
export async function renderPractice(root) {
  clear(root).append(loading());
  let data;
  try {
    data = await api.examples(lang());
  } catch {
    clear(root).append(failed());
    return;
  }
  const items = [...data.examples];
  let i = 0;
  let right = 0;
  const focusHeading = () => {
    const head = root.querySelector("h2");
    if (head) {
      head.setAttribute("tabindex", "-1");
      head.focus({ preventScroll: false });
    }
  };
  const next = (focus = true) => {
    clear(root);
    if (i >= items.length) {
      root.append(
        h(
          "section",
          { class: "card empty", "aria-labelledby": "q-h" },
          h("h2", { id: "q-h", class: "score-pill" }, t("ui.practice.final", { right, total: items.length })),
          h(
            "button",
            {
              class: "btn",
              type: "button",
              onclick: () => {
                i = 0;
                right = 0;
                next();
              },
            },
            t("ui.practice.again"),
          ),
        ),
      );
      if (focus) focusHeading();
      return;
    }
    const ex = items[i];
    const feedback = h("div", { "aria-live": "polite" });
    const message = h("p", { class: "quiz-text" }, ex.text);
    const tally = h("span", { class: "small muted" }, t("ui.practice.score", { right }));
    const choose = async (guess, buttons) => {
      buttons.forEach((b) => {
        b.disabled = true;
      });
      clear(feedback).append(loading());
      try {
        const r = await api.analyse({ text: ex.text, kind: "auto", language: lang(), context: {} });
        const correct = guess === ex.label;
        if (correct) right += 1;
        tally.textContent = t("ui.practice.score", { right });
        // Show the exact words behind the verdict, in place of the plain message.
        const detail = h("p", { class: "flag-detail", "aria-live": "polite" }, t("ui.result.tap_flag"));
        const { box, count } = highlighted(ex.text, r.evidence, detail);
        message.replaceWith(box);
        const clues = [...new Set(r.evidence.filter((e) => e.kind !== "guard").map((e) => e.label))].slice(
          0,
          5,
        );
        clear(feedback).append(
          h(
            "p",
            { class: `status ${correct ? "" : "error"}` },
            correct
              ? t("ui.practice.correct")
              : t("ui.practice.wrong", { answer: t(`ui.practice.${ex.label}`) }),
          ),
          h(
            "p",
            {},
            h(
              "span",
              { class: `band tone-${r.verdict.band}` },
              bandIcon(r.verdict.band),
              r.verdict.label,
              ` · ${r.verdict.score}/100`,
            ),
          ),
          h("p", {}, r.verdict.reason),
          count ? detail : null,
          h("h3", {}, t("ui.practice.clues")),
          clues.length
            ? h(
                "ul",
                { class: "clue-list" },
                clues.map((c) => h("li", {}, c)),
              )
            : h("p", { class: "muted" }, t("ui.practice.no_clues")),
          r.playbook ? h("p", { class: "muted" }, t("ui.pb.detected", { name: r.playbook.name })) : null,
          h(
            "button",
            {
              class: "btn",
              type: "button",
              onclick: () => {
                i += 1;
                next();
              },
            },
            i + 1 < items.length ? t("ui.practice.next") : t("ui.practice.finish"),
          ),
        );
        feedback.querySelector("button").focus();
      } catch {
        clear(feedback).append(failed());
      }
    };
    const scam = h("button", { class: "btn", type: "button" }, t("ui.practice.scam"));
    const legit = h("button", { class: "btn btn-quiet", type: "button" }, t("ui.practice.legit"));
    scam.addEventListener("click", () => choose("scam", [scam, legit]));
    legit.addEventListener("click", () => choose("legit", [scam, legit]));
    root.append(
      h(
        "section",
        { class: "card", "aria-labelledby": "q-h" },
        h(
          "div",
          { class: "card-head" },
          h("h2", { id: "q-h" }, t("ui.practice.question", { n: i + 1, total: items.length })),
          tally,
        ),
        message,
        h("p", { class: "small muted" }, t("ui.practice.note")),
        h("div", { class: "row" }, scam, legit),
        feedback,
      ),
    );
    if (focus) focusHeading();
  };
  next(false);
}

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
      h("p", { class: "muted" }, t("ui.about.eval_lede", { n: ev.heldout2.n, date: ev.generated })),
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
            ["heldout2", "heldout", "tuning"]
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

/** Render the compact verified-helplines panel. @param {HTMLElement} root */
export async function renderSide(root) {
  try {
    const list = await api.resources(lang());
    const urgent = list.filter((r) => r.kind === "phone" || r.kind === "url").slice(0, 4);
    const checked = urgent
      .map((r) => r.last_verified)
      .sort()
      .pop();
    const line = (r) =>
      h(
        "li",
        { class: "res" },
        h("strong", {}, r.name),
        " ",
        r.kind === "phone"
          ? h("a", { href: `tel:${r.value}` }, r.value)
          : h(
              "a",
              { href: r.value, target: "_blank", rel: "noopener noreferrer" },
              r.value.replace(/^https:\/\//, "").replace(/\/$/, ""),
            ),
        h("small", {}, r.description),
      );
    clear(root).append(
      h(
        "section",
        { class: "card", "aria-labelledby": "side-help-h" },
        h("p", { class: "eyebrow" }, t("ui.side.eyebrow")),
        h("h2", { id: "side-help-h" }, t("ui.side.title")),
        h("ul", { class: "res-list" }, urgent.map(line)),
        h("p", { class: "small muted side-note" }, t("ui.result.verified", { date: checked })),
        h("a", { class: "btn btn-quiet", href: "#/help" }, t("ui.side.plan")),
      ),
      h(
        "section",
        { class: "card", "aria-labelledby": "side-rules-h" },
        h("h2", { id: "side-rules-h" }, t("ui.side.rules_h")),
        h(
          "ul",
          {},
          ["rule1", "rule2", "rule3", "rule4"].map((k) => h("li", {}, t(`ui.side.${k}`))),
        ),
      ),
    );
  } catch {
    clear(root);
  }
}
