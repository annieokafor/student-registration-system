import { api } from "../api.js";
import { $, html, icon, render } from "../dom.js";
import * as session from "../session.js";
import { describeError, lockFor, stateBlock } from "../ui.js";

export function show(view, { params, signal, user }) {
  const token = params.get("token");
  // Take the token out of the address bar and history straight away: reloading or sharing the page
  // won't reuse it, and it never sits in the browser's history list.
  if (token) history.replaceState(null, "", "#/verify");

  render(view, html`<div class="page page--narrow"><h1 class="visually-hidden">Verify your email</h1><div id="verify-state"></div></div>`);
  const box = $("#verify-state", view);

  if (!token) {
    render(box, stateBlock({
      art: "envelope", title: "Open the link from your email",
      body: "This page confirms your address when you arrive from the link we emailed you. Already verified? You can log in.",
      action: user
        ? html`<a class="btn btn--primary" href="#/profile">${icon("i-user")}Go to my profile</a>`
        : html`<a class="btn btn--primary" href="#/login">${icon("i-lock")}Log in</a><a class="btn" href="#/check-email">${icon("i-mail")}Send a new link</a>`,
    }));
    return;
  }

  const check = async () => {
    render(box, html`
      <div class="state" role="status">
        <div class="verify-wait" aria-hidden="true">${icon("i-mark", "verify-wait__mark")}</div>
        <h2 class="state__title">Checking your link…</h2>
      </div>`);
    try {
      const result = await api(`/auth/verify?token=${encodeURIComponent(token)}`, { auth: false, signal });
      if (session.user()) {
        // An email change was confirmed while logged in: refresh the account so the new address shows.
        try { session.setUser(await api("/users/me", { signal })); } catch { /* not important */ }
      }
      render(box, html`
        <div class="state state--success" role="status">
          <div class="verified" aria-hidden="true">
            <span class="verified__stamp stamp-in">Verified</span>
            <svg class="verified__tick tick-draw" viewBox="0 0 24 24"><path d="m5 12.5 4.5 4.5L19 7.5"/></svg>
          </div>
          <h2 class="state__title">You're confirmed</h2>
          <p class="state__body">${result.message}</p>
          <div class="state__actions">${session.user()
            ? html`<a class="btn btn--primary" href="#/profile">${icon("i-user")}Back to my profile</a>`
            : html`<a class="btn btn--primary" href="#/login">${icon("i-arrow-right")}Log in</a>`}</div>
        </div>`);
      $(".btn", box)?.focus();
    } catch (error) {
      if (error.name === "AbortError") return;
      const linkProblem = error.status === 400;
      const { title, body } = describeError(error);
      render(box, stateBlock({
        art: "error", tone: "error",
        title: linkProblem ? "This link didn't work" : error.status === 409 ? "That email is taken now" : title,
        body: error.detail || body,
        action: linkProblem || error.status === 409
          ? (session.user()
            ? html`<a class="btn btn--primary" href="#/profile">${icon("i-user")}Go to my profile</a>`
            : html`<a class="btn btn--primary" href="#/check-email">${icon("i-mail")}Send a new link</a><a class="btn" href="#/login">${icon("i-lock")}Log in</a>`)
          : html`<button class="btn btn--highlight" type="button" data-retry>${icon("i-refresh")}<span class="btn__label">Try again</span></button>`,
      }));
      const retry = $("[data-retry]", box);
      if (retry) {
        retry.addEventListener("click", check);
        if (error.status === 429) lockFor(retry, Math.max(1, error.retryAfter || 60));
      }
    }
  };
  check();
}
