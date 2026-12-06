// UI strings come from i18n/*.json via /api/i18n/{lang}. No text is hard-coded in scripts.
import { api } from "./api.js";
import { $$ } from "./dom.js";

let table = {};
let current = "en";
const cache = new Map();

/** Load a language's strings and set the page lang attribute. @param {"en"|"hi"|"mr"} code */
export async function setLanguage(code) {
  if (!cache.has(code)) cache.set(code, await api.strings(code));
  table = cache.get(code);
  current = code;
  document.documentElement.lang = code;
  applyStatic(document);
}

/** The current UI language code. */
export const lang = () => current;

/**
 * Translate a key and fill {placeholders}. Missing keys fall back to the key itself.
 * @param {string} key
 * @param {Record<string, string|number>} [params]
 * @returns {string}
 */
export function t(key, params = {}) {
  const raw = table[key] ?? key;
  return raw.replace(/\{(\w+)\}/g, (m, k) => (k in params ? String(params[k]) : m));
}

/** Translate every element with data-i18n / data-i18n-placeholder under root. @param {ParentNode} root */
export function applyStatic(root) {
  for (const el of $$("[data-i18n]", root)) el.textContent = t(el.dataset.i18n);
  for (const el of $$("[data-i18n-placeholder]", root)) el.placeholder = t(el.dataset.i18nPlaceholder);
  for (const el of $$("[data-i18n-aria]", root)) el.setAttribute("aria-label", t(el.dataset.i18nAria));
}
