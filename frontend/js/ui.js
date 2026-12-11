import { $, $$, html, icon, raw } from "./dom.js";
import { confetti, reducedMotion, toast } from "../assets/motion.js";

// ---------------------------------------------------------------- errors, said kindly

/** A title and a sentence for any error, in plain language. */
export function describeError(error) {
  const status = error?.status ?? -1;
  const detail = error?.detail || "";
  if (status === 0) return { title: "Can't reach Roll Call", body: detail };
  if (status === 409) return { title: "That's already taken", body: detail };
  if (status === 403 && /not verified/i.test(detail)) {
    return { title: "Please verify your email first", body: "Use the link we emailed you, or ask for a new one." };
  }
  if (status === 403) return { title: "That isn't open to you", body: detail };
  if (status === 404) return { title: "We couldn't find that", body: detail };
  if (status === 413) return { title: "That file is too big", body: detail };
  if (status === 415) return { title: "That file type won't work", body: detail };
  if (status === 422) return { title: "A few details need fixing", body: detail };
  if (status === 429) return { title: "Let's take a short breather", body: "There were a lot of tries in a short time." };
  if (status >= 500) return { title: "Something went wrong on our side", body: detail };
  return { title: "Something went wrong", body: detail || "Please try again." };
}

/**
 * Show an error as a toast. A 429 gets a live countdown, and `lock` (a button) stays disabled until then.
 * Errors the app already handled (a 401 that logged you out) and aborted requests are ignored.
 */
export function showError(error, { lock } = {}) {
  if (!error || error.name === "AbortError" || error.handled) return;
  if (!("status" in error)) console.error(error);   // a bug, not an API answer: keep it visible for developers
  const { title, body } = describeError(error);
  if (error.status === 429) {
    const seconds = Math.max(1, error.retryAfter || 60);
    toast({ type: "wait", title, body, countdown: seconds });
    if (lock) lockFor(lock, seconds);
    return;
  }
  toast({ type: "error", title, body, duration: 7000 });
}

/** Disable a button for `seconds`, showing how long is left on it. */
export function lockFor(button, seconds) {
  const label = button.querySelector(".btn__label") || button;
  const original = label.textContent;
  const ends = Date.now() + seconds * 1000;
  button.disabled = true;
  button.dataset.locked = "true";
  const tick = () => {
    const left = Math.ceil((ends - Date.now()) / 1000);
    if (left <= 0 || !button.isConnected) {
      clearInterval(timer);
      label.textContent = original;
      button.disabled = false;
      delete button.dataset.locked;
      return;
    }
    label.textContent = `Try again in ${Math.floor(left / 60)}:${String(left % 60).padStart(2, "0")}`;
  };
  const timer = setInterval(tick, 1000);
  tick();
}

// ---------------------------------------------------------------- forms

/** One labelled form field. `name` must match the API's field name so 422 errors land in the right place. */
export function field({ name, label, type = "text", value = "", hint = "", attrs = "", iconName = "", options, prefix = "f" }) {
  const id = `${prefix}-${name}`;
  const described = [hint && `${id}-hint`, `${id}-error`].filter(Boolean).join(" ");
  const control = options
    ? html`<select class="input" id="${id}" name="${name}" aria-describedby="${described}" ${raw(attrs)}>
        ${options.map(([optionValue, optionLabel]) => html`<option value="${optionValue}" ${optionValue === value ? raw("selected") : ""}>${optionLabel}</option>`)}
      </select>`
    : html`<input class="input" id="${id}" name="${name}" type="${type}" value="${value}" aria-describedby="${described}" ${raw(attrs)}>`;
  const toggle = type === "password"
    ? html`<button class="btn btn--ghost btn--small btn--icon reveal" type="button" data-reveal="${id}" aria-pressed="false" aria-label="Show password">${icon("i-eye")}</button>`
    : "";
  return html`
    <div class="field" data-field="${name}">
      <label class="field__label" for="${id}">${label}</label>
      ${hint ? html`<p class="field__hint" id="${id}-hint">${hint}</p>` : ""}
      <div class="input-wrap">${iconName ? icon(iconName) : ""}${control}${toggle}</div>
      <p class="field__error" id="${id}-error" hidden></p>
    </div>`;
}

/** Wire up the show/hide buttons on password fields inside `root`. */
export function bindPasswordToggles(root) {
  for (const button of $$("[data-reveal]", root)) {
    button.addEventListener("click", () => {
      const input = document.getElementById(button.dataset.reveal);
      const show = input.type === "password";
      input.type = show ? "text" : "password";
      button.setAttribute("aria-pressed", String(show));
      button.setAttribute("aria-label", show ? "Hide password" : "Show password");
    });
  }
}

export function clearErrors(form) {
  for (const wrapper of $$(".field--error", form)) wrapper.classList.remove("field--error");
  for (const message of $$(".field__error", form)) { message.hidden = true; message.textContent = ""; }
  for (const input of $$("[aria-invalid]", form)) input.removeAttribute("aria-invalid");
  const alert = $(".form-alert", form);
  if (alert) alert.remove();
}

/** Show errors next to their fields and move focus to the first one. Returns true if any were shown. */
export function showFieldErrors(form, errors) {
  let first = null;
  for (const [name, message] of Object.entries(errors)) {
    const wrapper = $(`[data-field="${CSS.escape(name)}"]`, form);
    if (!wrapper) continue;
    const control = $("input, select, textarea", wrapper);
    const box = $(".field__error", wrapper);
    wrapper.classList.remove("field--error");
    void wrapper.offsetWidth;   // replay the nudge when the same field fails twice
    wrapper.classList.add("field--error");
    box.hidden = false;
    box.innerHTML = html`${icon("i-alert")}<span>${message}</span>`.toString();
    control?.setAttribute("aria-invalid", "true");
    first ??= control;
  }
  first?.focus();
  return !!first;
}

/** A message at the top of a form (role=alert, so screen readers hear it). `extra` is trusted markup. */
export function formAlert(form, { title, body = "", type = "error", extra = "" }) {
  $(".form-alert", form)?.remove();
  const alert = document.createElement("div");
  alert.className = `form-alert form-alert--${type} pop`;
  alert.setAttribute("role", type === "error" ? "alert" : "status");
  alert.innerHTML = html`${icon(type === "error" ? "i-alert" : type === "wait" ? "i-clock" : "i-sparkle")}
    <div><p class="form-alert__title">${title}</p>${body ? html`<p>${body}</p>` : ""}${raw(String(extra))}</div>`.toString();
  form.prepend(alert);
  return alert;
}

/** Put a button into its "working" state (spinner, disabled) and back. */
export function busy(button, on) {
  if (!button) return;
  if (on) {
    button.disabled = true;
    button.setAttribute("aria-busy", "true");
    const spinner = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    spinner.setAttribute("class", "spinner");
    spinner.setAttribute("viewBox", "0 0 24 24");
    spinner.setAttribute("aria-hidden", "true");
    spinner.innerHTML = '<circle cx="12" cy="12" r="9"/>';
    const firstIcon = button.querySelector("svg.icon");
    if (firstIcon) firstIcon.hidden = true;
    button.prepend(spinner);
  } else {
    button.removeAttribute("aria-busy");
    button.querySelector(".spinner")?.remove();
    const firstIcon = button.querySelector("svg.icon");
    if (firstIcon) firstIcon.hidden = false;
    if (!button.dataset.locked) button.disabled = false;
  }
}

/** Read a form as a plain object of trimmed strings. */
export function formValues(form) {
  const values = {};
  for (const [key, value] of new FormData(form)) values[key] = typeof value === "string" ? value.trim() : value;
  return values;
}

export const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

// ---------------------------------------------------------------- course tickets

export function ticket(course, { action = "none", enrolled = false, semester = 2 } = {}) {
  const pips = [1, 2, 3].map((n) => raw(`<i class="${n <= course.credits ? "on" : ""}"></i>`));
  return html`
  <article class="ticket" data-course-id="${course.id}" aria-labelledby="course-${course.id}-title">
    <div class="ticket__paper">
      <div class="ticket__head">
        <span class="ticket__code">${course.code}</span>
        <span class="ticket__credits"><span class="pips" aria-hidden="true">${pips}</span>${course.credits} cr<span class="visually-hidden">edit${course.credits === 1 ? "" : "s"}</span></span>
      </div>
      <div class="ticket__body">
        <h3 class="ticket__title" id="course-${course.id}-title">${course.name}</h3>
        <p class="ticket__meta">${icon("i-user")}<span>${course.lecturer}</span></p>
        ${course.tags.length ? html`<ul class="chips tag-list" aria-label="Tags">${course.tags.map((tag) => html`<li class="tag">${tag}</li>`)}</ul>` : ""}
      </div>
      <div class="ticket__stub">${ticketStub(course, { action, enrolled, semester })}</div>
    </div>
    ${enrolled ? raw('<span class="stamp-mark" aria-hidden="true">Enrolled</span>') : ""}
  </article>`;
}

export function ticketStub(course, { action, enrolled, semester }) {
  const named = html`<span class="visually-hidden"> ${course.code} ${course.name}</span>`;
  switch (action) {
    case "student":
      return enrolled
        ? html`<span class="mono stub-note stub-note--ok">${icon("i-check")}On your list</span>
            <button class="btn btn--small" type="button" data-action="drop">${icon("i-minus")}<span class="btn__label">Drop</span>${named}</button>`
        : html`<span class="mono stub-note" data-semester-label>SEM ${semester}</span>
            <button class="btn btn--primary btn--small" type="button" data-action="enroll">${icon("i-check")}<span class="btn__label">Enrol</span>${named}</button>`;
    case "mine":
      return html`<span class="mono stub-note stub-note--ok">${icon("i-check")}Enrolled</span>
        <button class="btn btn--small" type="button" data-action="drop">${icon("i-minus")}<span class="btn__label">Drop</span>${named}</button>`;
    case "guest":
      return html`<span class="mono stub-note">Open</span>
        <a class="btn btn--small" href="#/login?next=%2Fcourses">${icon("i-lock")}<span class="btn__label">Log in to enrol</span>${named}</a>`;
    case "staff":
      return html`<span class="mono stub-note">ID ${course.id}</span>
        <a class="btn btn--small" href="#/staff?edit=${course.id}">${icon("i-pencil")}<span class="btn__label">Edit</span>${named}</a>`;
    default:
      return html`<span class="mono stub-note">${course.code}</span><span class="mono stub-note">${course.credits} credit${course.credits === 1 ? "" : "s"}</span>`;
  }
}

/** Change a ticket between enrolled and not, in place (so focus can move to the new button). */
export function setTicketState(card, course, state) {
  $(".ticket__stub", card).innerHTML = ticketStub(course, state).toString();
  const mark = $(".stamp-mark", card);
  if (state.enrolled && !mark) {
    card.insertAdjacentHTML("beforeend", '<span class="stamp-mark stamp-in" aria-hidden="true">Enrolled</span>');
  } else if (!state.enrolled && mark) {
    if (reducedMotion()) mark.remove();
    else mark.animate([{ opacity: 0.9 }, { opacity: 0, transform: "rotate(-11deg) scale(1.3)" }], { duration: 260, easing: "ease-in" })
      .finished.then(() => mark.remove());
  }
}

/** The enrol celebration: the stamp thuds down (setTicketState), the card bounces, confetti flies. */
export function celebrate(card, from) {
  if (reducedMotion()) return;
  card.animate(
    [{ transform: "none" }, { transform: "translateY(-6px) rotate(-1deg) scale(1.02)" }, { transform: "none" }],
    { duration: 520, easing: "cubic-bezier(0.34, 1.56, 0.64, 1)" },
  );
  confetti(from || card);
}

export function skeletonTickets(count = 6) {
  const one = raw(`
  <article class="ticket ticket--skeleton" aria-hidden="true">
    <div class="ticket__paper">
      <div class="ticket__head"><span class="skeleton sk-code"></span><span class="skeleton sk-small"></span></div>
      <div class="ticket__body">
        <div class="skeleton skeleton-line sk-title"></div>
        <div class="skeleton skeleton-line sk-half"></div>
        <div class="sk-row"><span class="skeleton sk-tag"></span><span class="skeleton sk-tag sk-tag--short"></span></div>
      </div>
      <div class="ticket__stub"><span class="skeleton sk-small"></span><span class="skeleton sk-button"></span></div>
    </div>
  </article>`);
  return Array.from({ length: count }, () => one);
}

/** Wrap skeletons so screen readers hear "Loading…" once instead of a pile of empty boxes. */
export function loading(label, content) {
  return html`<div class="loading" role="status" aria-live="polite"><span class="visually-hidden">${label}</span>${content}</div>`;
}

// ---------------------------------------------------------------- empty and error states

const ART = {
  search: `
    <svg viewBox="0 0 160 120" class="art art--search" aria-hidden="true">
      <rect class="art__card" x="22" y="30" width="86" height="64" rx="10"/>
      <path class="art__line" d="M36 50h46M36 62h30M36 74h38"/>
      <g class="art__lens"><circle cx="104" cy="58" r="20"/><path d="m119 73 17 17"/></g>
    </svg>`,
  desk: `
    <svg viewBox="0 0 160 120" class="art art--desk" aria-hidden="true">
      <path class="art__line" d="M18 98h124"/>
      <rect class="art__card art__card--tilt" x="40" y="40" width="80" height="50" rx="9"/>
      <path class="art__dash" d="M40 72h80"/>
      <g class="art__float"><circle class="art__sun" cx="122" cy="30" r="10"/></g>
      <path class="art__spark" d="M30 30v10M25 35h10"/>
    </svg>`,
  error: `
    <svg viewBox="0 0 160 120" class="art art--error" aria-hidden="true">
      <g class="art__left"><path class="art__card" d="M30 34h44l-6 10 8 10-8 10 6 10-6 10H30a8 8 0 0 1-8-8V42a8 8 0 0 1 8-8z"/></g>
      <g class="art__right"><path class="art__card" d="M86 34h44a8 8 0 0 1 8 8v42a8 8 0 0 1-8 8H86l6-10-6-10 8-10-8-10 8-10z"/></g>
      <path class="art__spark" d="M80 18v8M74 22h12"/>
    </svg>`,
  envelope: `
    <svg viewBox="0 0 160 120" class="art art--envelope" aria-hidden="true">
      <g class="art__letter"><rect x="44" y="22" width="72" height="56" rx="6"/><path d="M56 38h48M56 50h36M56 62h42"/></g>
      <path class="art__env" d="M30 52h100v50a6 6 0 0 1-6 6H36a6 6 0 0 1-6-6z"/>
      <path class="art__flap" d="m30 54 50 30 50-30"/>
      <path class="art__spark" d="M138 30v10M133 35h10"/>
    </svg>`,
  lock: `
    <svg viewBox="0 0 160 120" class="art art--lock" aria-hidden="true">
      <path class="art__line" d="M62 54V42a18 18 0 0 1 36 0v12"/>
      <rect class="art__card" x="50" y="54" width="60" height="46" rx="10"/>
      <circle class="art__sun" cx="80" cy="76" r="6"/>
    </svg>`,
};

/** A friendly state with a small animated drawing. action: trusted markup (a button or link). */
export function stateBlock({ art = "desk", title, body = "", action = "", tone = "neutral", level = 2 }) {
  const tag = level === 1 ? "h1" : "h2";
  return html`
    <div class="state state--${tone}">
      ${raw(ART[art] || ART.desk)}
      ${raw(`<${tag} class="state__title">`)}${title}${raw(`</${tag}>`)}
      ${body ? html`<p class="state__body">${body}</p>` : ""}
      ${action ? html`<div class="state__actions">${action}</div>` : ""}
    </div>`;
}

/** An error state for a section that failed to load, with a Retry button wired to `retry`. */
export function errorState(container, error, retry) {
  const { title, body } = describeError(error);
  container.innerHTML = stateBlock({
    art: "error", tone: "error", title, body,
    action: html`<button class="btn btn--highlight" type="button" data-retry>${icon("i-refresh")}<span class="btn__label">Try again</span></button>`,
  }).toString();
  const button = $("[data-retry]", container);
  button.addEventListener("click", retry);
  if (error.status === 429) lockFor(button, Math.max(1, error.retryAfter || 60));
}

// ---------------------------------------------------------------- list filtering

/**
 * Show only the items that pass `keep`, animating the change: cards that stay glide to their new place
 * (FLIP), cards that come back fade up. With reduced motion it simply shows and hides.
 */
export function filterItems(items, keep) {
  const motion = !reducedMotion();
  const before = new Map();
  if (motion) for (const item of items) if (!item.hidden) before.set(item, item.getBoundingClientRect());
  for (const item of items) item.hidden = !keep(item);
  if (!motion) return;
  for (const item of items) {
    if (item.hidden) continue;
    const first = before.get(item);
    if (!first) {
      item.animate([{ opacity: 0, transform: "translateY(14px) scale(0.96)" }, { opacity: 1, transform: "none" }],
        { duration: 320, easing: "cubic-bezier(0.22, 1, 0.36, 1)" });
      continue;
    }
    const last = item.getBoundingClientRect();
    const dx = first.left - last.left, dy = first.top - last.top;
    if (Math.abs(dx) + Math.abs(dy) < 1) continue;
    item.animate([{ transform: `translate(${dx}px, ${dy}px)` }, { transform: "none" }],
      { duration: 380, easing: "cubic-bezier(0.22, 1, 0.36, 1)" });
  }
}

/** Animate an item out, remove it, and let its neighbours glide into the gap. */
export async function removeItem(item) {
  if (reducedMotion()) { item.remove(); return; }
  await item.animate(
    [{ opacity: 1, transform: "none" }, { opacity: 0, transform: "scale(0.88) rotate(-2deg)" }],
    { duration: 260, easing: "cubic-bezier(0.4, 0, 1, 1)", fill: "forwards" },
  ).finished;
  const siblings = [...(item.parentElement?.children || [])].filter((el) => el !== item && !el.hidden);
  const before = new Map(siblings.map((el) => [el, el.getBoundingClientRect()]));
  item.remove();
  for (const el of siblings) {
    const first = before.get(el), last = el.getBoundingClientRect();
    const dx = first.left - last.left, dy = first.top - last.top;
    if (Math.abs(dx) + Math.abs(dy) < 1) continue;
    el.animate([{ transform: `translate(${dx}px, ${dy}px)` }, { transform: "none" }],
      { duration: 380, easing: "cubic-bezier(0.22, 1, 0.36, 1)" });
  }
}
