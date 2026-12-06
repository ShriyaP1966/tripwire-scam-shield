// Tripwire front end: hash router, form, language and theme. No framework, no build step.
import { api, ApiError } from "./api.js";
import { $, $$, h, clear } from "./dom.js";
import { setLanguage, t, lang, applyStatic } from "./i18n.js";
import { renderResult } from "./render.js";
import { renderSide } from "./views.js";

const ROUTES = ["check", "xray", "playbooks", "help", "practice", "about"];
const state = { result: null, text: "", meta: null, busy: false };

// ---- per-tab code, loaded on first open -----------------------------------------------------------
// Each tab's script is fetched the first time the tab opens, with the same ?v= asset version as this
// file, so the service worker caches it and a deploy never mixes old and new modules.
const ASSET_V = new URL(import.meta.url).searchParams.get("v") || "dev";
const TAB_MODULES = {
  xray: "./xray.js",
  playbooks: "./tabs/playbooks.js",
  help: "./tabs/help.js",
  practice: "./tabs/practice.js",
  about: "./tabs/about.js",
};
const loadedTabs = new Map();
/** The module for a tab, imported once. @param {keyof typeof TAB_MODULES} view */
function tabModule(view) {
  if (!loadedTabs.has(view))
    loadedTabs.set(view, import(`${TAB_MODULES[view]}?v=${encodeURIComponent(ASSET_V)}`));
  return loadedTabs.get(view);
}

// ---- theme & language (preferences only; never message content) --------------------------------
/** Apply a theme ("light" | "dark") and relabel the toggle button. @param {string} theme */
function applyTheme(theme) {
  document.documentElement.dataset.theme = theme;
  const btn = $("#theme-btn");
  btn.setAttribute("aria-pressed", String(theme === "dark"));
  btn.dataset.i18n = theme === "dark" ? "ui.theme.light" : "ui.theme.dark";
  btn.textContent = t(btn.dataset.i18n);
}

/** Read a saved preference, or the fallback when storage is unavailable. */
function savedPref(key, fallback) {
  try {
    return localStorage.getItem(key) || fallback;
  } catch {
    return fallback;
  }
}
/** Save a preference (theme or language only, never message text). */
function savePref(key, value) {
  try {
    localStorage.setItem(key, value);
  } catch {
    /* private mode */
  }
}

// ---- context selects ----------------------------------------------------------------------------
/** Fill the context selects from /api/meta in the current language. */
function fillContext() {
  if (!state.meta) return;
  for (const sel of $$("select[data-ctx]")) {
    const field = sel.dataset.ctx;
    const keep = sel.value;
    clear(sel);
    for (const value of state.meta.context[field])
      sel.append(h("option", { value }, t(`ui.ctx.${field}.${value}`)));
    if (keep) sel.value = keep;
  }
}

/** The user's context answers, with empty answers left out. @returns {Record<string,string>} */
function readContext() {
  const ctx = {};
  for (const sel of $$("select[data-ctx]")) ctx[sel.dataset.ctx] = sel.value;
  return ctx;
}

/** Render the labelled synthetic example chips. */
async function loadExamples() {
  const list = $("#examples");
  try {
    const data = await api.examples(lang());
    clear(list);
    for (const ex of data.examples) {
      const b = h(
        "button",
        { class: "chip", type: "button", "data-label": ex.label, title: t(`ui.practice.${ex.label}`) },
        h("span", { class: "dot", "aria-hidden": "true" }),
        ex.title,
        h("span", { class: "sr-only" }, ` (${t(`ui.practice.${ex.label}`)})`),
      );
      b.addEventListener("click", () => {
        $("#msg").value = ex.text;
        $("#kind").value = "auto";
        updateCount();
        analyse();
      });
      list.append(h("li", {}, b));
    }
  } catch {
    clear(list);
  }
}

// ---- analysis ------------------------------------------------------------------------------------
/** Update the character counter under the message box. */
function updateCount() {
  $("#msg-count").textContent = `${$("#msg").value.length} / 8000`;
}

/** Show a status line; errors are announced assertively. */
function setStatus(message, isError = false) {
  const el = $("#form-status");
  el.hidden = !message;
  el.textContent = message || "";
  el.classList.toggle("error", isError);
  if (isError) el.setAttribute("role", "alert");
  else el.setAttribute("role", "status");
}

/** A friendly, translated message for an API error. @param {unknown} err */
function errorMessage(err) {
  if (!(err instanceof ApiError)) return t("ui.error.generic");
  if (err.status === 429) return t("ui.error.rate", { s: err.retryAfter || "30" });
  if (err.status === 413) return t("ui.error.too_long");
  if (err.status === 422) return t("ui.error.invalid");
  if (err.status === 0) return t("ui.error.network");
  return t("ui.error.generic");
}

/**
 * Analyse the message box, render the result and move focus to its heading.
 * @param {{focus?: boolean}} [opts] Set focus to false when re-rendering after a language switch.
 */
async function analyse({ focus = true } = {}) {
  const text = $("#msg").value;
  if (!text.trim()) {
    setStatus(t("ui.error.empty"), true);
    $("#msg").focus();
    return;
  }
  if (state.busy) return;
  state.busy = true;
  const btn = $("#analyse-btn");
  btn.disabled = true;
  btn.prepend(h("span", { class: "spinner", "aria-hidden": "true" }));
  const result = $("#result");
  result.setAttribute("aria-busy", "true");
  setStatus(t("ui.check.working"));
  try {
    const r = await api.analyse({ text, kind: $("#kind").value, language: lang(), context: readContext() });
    state.result = r;
    state.text = text;
    setStatus("");
    const heading = renderResult(result, r, text);
    if (focus) heading.focus();
  } catch (err) {
    setStatus(errorMessage(err), true);
  } finally {
    state.busy = false;
    btn.disabled = false;
    btn.querySelector(".spinner")?.remove();
    result.setAttribute("aria-busy", "false");
  }
}

// ---- router --------------------------------------------------------------------------------------
/** Show the view named in the URL hash and render it. */
async function route() {
  const name = location.hash.replace(/^#\/?/, "").split("?")[0] || "check";
  const view = ROUTES.includes(name) ? name : "check";
  for (const sec of $$("[data-view]")) sec.hidden = sec.dataset.view !== view;
  for (const a of $$("[data-route]")) {
    if (a.dataset.route === view) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  }
  $("#site-nav").classList.remove("open");
  $(".menu-toggle").setAttribute("aria-expanded", "false");
  document.title = `${t(`ui.tab.${view}`)} · Tripwire`;
  if (!(view in TAB_MODULES)) return;
  const mod = await tabModule(view);
  if (view === "xray") mod.renderXray($("#xray-body"), state.result);
  if (view === "playbooks") await mod.renderPlaybooks($("#pb-body"));
  if (view === "help")
    await mod.renderHelp(
      $("#help-options"),
      $("#help-body"),
      state.result?.context?.already !== "nothing" ? state.result?.context?.already : null,
    );
  if (view === "practice") await mod.renderPractice($("#practice-body"));
  if (view === "about") await mod.renderAbout($("#about-meta"), $("#about-eval"));
}

/** Route, then move focus to the new view's heading for keyboard and screen-reader users. */
function routeAndFocus() {
  route().then(() => {
    const view = $("[data-view]:not([hidden]) h1");
    if (view && document.activeElement === document.body) {
      view.setAttribute("tabindex", "-1");
      view.focus({ preventScroll: true });
    }
  });
}

// ---- installable app: service worker and share target ----------------------------------------------
// Text shared from another app arrives as #/check?share=<text> (see web/sw.js). It is moved into the
// message box and immediately removed from the address bar and history; it is never stored.
function takeShared() {
  const query = location.hash.split("?")[1];
  if (!query) return false;
  const text = new URLSearchParams(query).get("share");
  if (text === null) return false;
  history.replaceState(null, "", `${location.pathname}#/check`);
  $("#msg").value = text.slice(0, $("#msg").maxLength);
  updateCount();
  return Boolean(text.trim());
}

function registerWorker() {
  if (!("serviceWorker" in navigator)) return;
  navigator.serviceWorker.register(`/sw.js?v=${encodeURIComponent(ASSET_V)}`, { scope: "/" }).catch(() => {
    /* the app works the same without it */
  });
}

// ---- boot ----------------------------------------------------------------------------------------
/** Start the app: language, theme, metadata, event handlers and the first route. */
async function boot() {
  const initialLang = savedPref("tripwire.lang", (navigator.language || "en").slice(0, 2));
  const langCode = ["en", "hi", "mr"].includes(initialLang) ? initialLang : "en";
  await setLanguage(langCode);
  $("#lang-select").value = langCode;
  const prefersDark = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
  applyTheme(savedPref("tripwire.theme", prefersDark ? "dark" : "light"));

  try {
    state.meta = await api.meta();
  } catch {
    state.meta = null;
  }
  fillContext();
  loadExamples();
  renderSide($("#side"));

  $("#check-form").addEventListener("submit", (e) => {
    e.preventDefault();
    analyse();
  });
  $("#msg").addEventListener("input", updateCount);
  $("#msg").addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key === "Enter") analyse();
  });
  $("#clear-btn").addEventListener("click", () => {
    $("#msg").value = "";
    updateCount();
    clear($("#result"));
    state.result = null;
    setStatus("");
    $("#msg").focus();
  });
  $("#theme-btn").addEventListener("click", () => {
    const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    savePref("tripwire.theme", next);
    applyTheme(next);
  });
  $("#lang-select").addEventListener("change", async (e) => {
    savePref("tripwire.lang", e.target.value);
    await setLanguage(e.target.value);
    applyTheme(document.documentElement.dataset.theme);
    fillContext();
    loadExamples();
    renderSide($("#side"));
    if (state.result && $("#msg").value === state.text) await analyse({ focus: false });
    await route();
  });
  $(".menu-toggle").addEventListener("click", (e) => {
    const nav = $("#site-nav");
    const open = !nav.classList.contains("open");
    nav.classList.toggle("open", open);
    e.currentTarget.setAttribute("aria-expanded", String(open));
  });
  window.addEventListener("hashchange", () => {
    if (takeShared()) analyse();
    routeAndFocus();
  });
  applyStatic(document);
  updateCount();
  const shared = takeShared();
  await route();
  if (shared) await analyse();
  registerWorker();
}

boot();
