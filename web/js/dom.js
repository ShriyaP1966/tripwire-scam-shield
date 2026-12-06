// Tiny DOM helpers. User-supplied text only ever goes through textContent / createTextNode.
const SVG_NS = "http://www.w3.org/2000/svg";

/**
 * Create an HTML element. Children are appended as nodes or text, never parsed as HTML.
 * @param {string} tag
 * @param {Record<string, any>} [attrs] Attributes; "on*" functions become listeners.
 * @param {...any} children
 * @returns {HTMLElement}
 */
export function h(tag, attrs = {}, ...children) {
  const el = document.createElement(tag);
  setAttrs(el, attrs);
  append(el, children);
  return el;
}

/** Create an SVG element, like h(). @returns {SVGElement} */
export function s(tag, attrs = {}, ...children) {
  const el = document.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs))
    if (v !== null && v !== undefined) el.setAttribute(k, String(v));
  append(el, children);
  return el;
}

/** Set attributes and listeners; null and false values are skipped. */
function setAttrs(el, attrs) {
  for (const [k, v] of Object.entries(attrs)) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "class") el.className = v;
    else if (k === "text") el.textContent = v;
    else if (k.startsWith("on") && typeof v === "function") el.addEventListener(k.slice(2), v);
    else if (v === true) el.setAttribute(k, "");
    else el.setAttribute(k, String(v));
  }
}

/** Append children as nodes or text nodes (strings are never parsed as HTML). */
function append(el, children) {
  for (const c of children.flat(Infinity)) {
    if (c === null || c === undefined || c === false) continue;
    el.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
}

/** Remove every child of an element. @param {Element} el @returns {Element} */
export function clear(el) {
  el.replaceChildren();
  return el;
}

/** querySelector shorthand. */
export const $ = (sel, root = document) => root.querySelector(sel);
/** querySelectorAll shorthand, returning an array. */
export const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

let toastTimer;
/** Show a short, polite status toast. @param {string} message */
export function toast(message) {
  const el = $("#toast");
  el.textContent = message;
  el.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    el.hidden = true;
  }, 3500);
}

/** Copy text to the clipboard, with a fallback for older browsers. @param {string} text */
export async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    const ta = h("textarea", { class: "sr-only", "aria-hidden": "true" });
    ta.value = text;
    document.body.append(ta);
    ta.select();
    const ok = document.execCommand("copy");
    ta.parentNode.removeChild(ta);
    return ok;
  }
}
