import { toast } from "../../assets/motion.js";
import { api } from "../api.js";
import { $, html, icon, render } from "../dom.js";
import * as session from "../session.js";
import {
  bindPasswordToggles, busy, clearErrors, EMAIL_PATTERN, field, formAlert, formValues, showError, showFieldErrors,
} from "../ui.js";
import { PENDING_EMAIL_KEY } from "./register.js";

export function show(view, { params, navigate, safeNext, homeFor, signal }) {
  const next = safeNext(params.get("next"));
  render(view, html`
    <div class="page page--narrow">
      <div class="auth-card">
        <span class="auth-card__mark" aria-hidden="true">${icon("i-mark")}</span>
        <p class="eyebrow">Welcome back</p>
        <h1>Log in</h1>
        ${next ? html`<p class="muted">Log in to carry on where you were.</p>` : ""}
        <form class="panel form" id="login-form" novalidate>
          ${field({ name: "username", label: "Email", type: "email", iconName: "i-mail", prefix: "login", attrs: 'autocomplete="username" required spellcheck="false"' })}
          ${field({ name: "password", label: "Password", type: "password", iconName: "i-lock", prefix: "login", attrs: 'autocomplete="current-password" required' })}
          <div class="form__actions">
            <button class="btn btn--primary btn--block" type="submit">${icon("i-arrow-right")}<span class="btn__label">Log in</span></button>
          </div>
        </form>
        <p class="auth-card__foot">New here? <a href="#/register">Create an account</a> · <a href="#/check-email">Resend my verification link</a></p>
      </div>
    </div>`);

  const form = $("#login-form", view);
  bindPasswordToggles(form);
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    clearErrors(form);
    const values = formValues(form);
    const problems = {};
    if (!EMAIL_PATTERN.test(values.username)) problems.username = values.username ? "Enter a valid email address." : "Enter your email.";
    if (!values.password) problems.password = "Enter your password.";
    if (showFieldErrors(form, problems)) return;

    const button = $('button[type="submit"]', form);
    busy(button, true);
    try {
      // OAuth2 password flow: the API wants form fields named username and password.
      const token = await api("/token", { method: "POST", auth: false, form: { username: values.username, password: $("#login-password", form).value }, signal });
      session.start(token.access_token, token.expires_in);
      const user = await api("/users/me", { signal });
      session.setUser(user);
      toast({ type: "success", title: "You're in", body: `Logged in as ${user.email}.`, duration: 3500 });
      navigate(next || homeFor(user), { replace: true });
    } catch (error) {
      if (error.name === "AbortError") return;
      handleLoginError(form, error, values.username, button);
    } finally {
      busy(button, false);
    }
  });
}

function handleLoginError(form, error, email, button) {
  if (error.status === 401) {
    formAlert(form, { title: "That email and password don't match", body: "Check for typos (and Caps Lock), then try again." });
    const password = $("#login-password", form);
    password.select();
    password.focus();
  } else if (error.status === 403 && /not verified/i.test(error.detail)) {
    const alert = formAlert(form, {
      type: "info",
      title: "Please verify your email first",
      body: `Your password is right, but ${email} hasn't been confirmed yet. Use the link we emailed you, or get a new one.`,
      extra: html`<p class="form-alert__links"><a href="#/check-email" data-resend>Send me a new link</a></p>`,
    });
    $("[data-resend]", alert).addEventListener("click", () => sessionStorage.setItem(PENDING_EMAIL_KEY, email.toLowerCase()));
    $("[data-resend]", alert).focus();
  } else if (error.status === 403) {
    formAlert(form, { title: "This account can't log in", body: `${error.detail}. If you think that's a mistake, contact the registry.` });
  } else if (error.status === 422) {
    showFieldErrors(form, error.fieldErrors);
  } else {
    showError(error, { lock: button });
    if (error.status === 429) {
      formAlert(form, { type: "wait", title: "Too many tries for now", body: "To keep accounts safe we pause logins for a little while. The button unlocks when you can try again." });
    }
  }
}
