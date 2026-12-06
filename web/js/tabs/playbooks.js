// Playbooks tab, loaded on first open (dynamic import from app.js).
import { api } from "../api.js";
import { h, clear } from "../dom.js";
import { t, lang } from "../i18n.js";
import { loading, failed } from "../views.js";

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
