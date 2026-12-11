// Small DOM helpers. html`` escapes every value it is given, so text from the API (names, course titles,
// tags) can never turn into markup or script. Use raw() only for markup this code wrote itself.

const ESCAPES = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;", "`": "&#96;" };

export function escapeHTML(value) {
  return String(value).replace(/[&<>"'`]/g, (char) => ESCAPES[char]);
}

class SafeHTML {
  constructor(value) { this.value = value; }
  toString() { return this.value; }
}

/** Mark markup as trusted. Only for strings written in this codebase, never for API data. */
export const raw = (markup) => new SafeHTML(markup);

function interpolate(value) {
  if (value == null || value === false || value === true) return "";
  if (value instanceof SafeHTML) return value.value;
  if (Array.isArray(value)) return value.map(interpolate).join("");
  return escapeHTML(value);
}

/** Tagged template: html`<p>${userText}</p>` escapes userText. Arrays are joined; null/false render nothing. */
export function html(strings, ...values) {
  let out = strings[0];
  values.forEach((value, i) => { out += interpolate(value) + strings[i + 1]; });
  return new SafeHTML(out);
}

/** Replace an element's content with html`` output. */
export function render(element, markup) {
  element.innerHTML = markup instanceof SafeHTML ? markup.value : escapeHTML(markup);
  return element;
}

/** Build a single element from html`` output. */
export function element(markup) {
  const template = document.createElement("template");
  template.innerHTML = String(markup).trim();
  return template.content.firstElementChild;
}

const SPRITE = document.querySelector('meta[name="icons"]')?.content || "assets/icons.svg";

export function icon(name, className = "icon") {
  return raw(`<svg class="${className}" aria-hidden="true" focusable="false"><use href="${SPRITE}#${name}"/></svg>`);
}

export const $ = (selector, root = document) => root.querySelector(selector);
export const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];

export function debounce(fn, ms) {
  let timer = 0;
  return (...args) => { clearTimeout(timer); timer = setTimeout(() => fn(...args), ms); };
}

export function plural(count, one, many = `${one}s`) {
  return `${count} ${count === 1 ? one : many}`;
}

export function formatDate(iso) {
  const date = new Date(/[zZ]|[+-]\d\d:\d\d$/.test(iso) ? iso : `${iso}Z`);   // the API's datetimes are UTC
  return date.toLocaleDateString(undefined, { day: "numeric", month: "long", year: "numeric" });
}
