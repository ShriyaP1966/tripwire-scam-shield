// Help tab, loaded on first open (dynamic import from app.js).
import { api } from "../api.js";
import { h, clear } from "../dom.js";
import { t, lang } from "../i18n.js";
import { planCard } from "../render.js";
import { loading, failed } from "../views.js";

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
