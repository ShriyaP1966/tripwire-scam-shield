// Shared view helpers and the helplines side panel (needed at boot). Tab views live in tabs/.
import { api } from "./api.js";
import { h, clear } from "./dom.js";
import { t, lang } from "./i18n.js";

/** Loading placeholder. */
export const loading = () => h("p", { class: "status" }, t("ui.loading"));
/** Load-failure message. */
export const failed = () => h("p", { class: "status error", role: "alert" }, t("ui.error.load"));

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
