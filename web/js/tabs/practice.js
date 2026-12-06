// Practice tab, loaded on first open (dynamic import from app.js).
import { api } from "../api.js";
import { h, clear } from "../dom.js";
import { t, lang } from "../i18n.js";
import { bandIcon, highlighted } from "../render.js";
import { loading, failed } from "../views.js";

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
