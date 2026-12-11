import { api } from "../api.js";
import { $, html, icon, render } from "../dom.js";
import { toast } from "../../assets/motion.js";
import { busy, clearErrors, EMAIL_PATTERN, field, formValues, showError, showFieldErrors, stateBlock } from "../ui.js";
import { PENDING_EMAIL_KEY } from "./register.js";

export function show(view, { signal }) {
  const email = sessionStorage.getItem(PENDING_EMAIL_KEY) || "";
  render(view, html`
    <div class="page page--narrow">
      ${stateBlock({
        art: "envelope",
        title: "Check your email",
        level: 1,
        body: email
          ? `We sent a link to ${email}. Open it to confirm your address, then log in. The link works for 24 hours.`
          : "We sent you a link. Open it to confirm your address, then log in. The link works for 24 hours.",
      })}
      <form class="panel form resend" id="resend-form" novalidate>
        <h2 class="h4">Nothing arrived?</h2>
        <p class="muted">Check your spam folder first. Still nothing? We can send a fresh link.</p>
        ${field({ name: "email", label: "Email", type: "email", value: email, iconName: "i-mail", prefix: "resend", attrs: 'autocomplete="email" required spellcheck="false"' })}
        <div class="form__actions">
          <button class="btn btn--highlight" type="submit">${icon("i-refresh")}<span class="btn__label">Send a new link</span></button>
          <a href="#/login">I've verified, log me in</a>
        </div>
      </form>
      <p class="dev-note">${icon("i-sparkle")}<span>Running Roll Call on your own computer? Emails aren't really sent:
        each one, link included, is printed in the terminal where the server is running.</span></p>
    </div>`);

  const form = $("#resend-form", view);
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    clearErrors(form);
    const { email: address } = formValues(form);
    if (!EMAIL_PATTERN.test(address)) { showFieldErrors(form, { email: "Enter the email you signed up with." }); return; }
    const button = $('button[type="submit"]', form);
    busy(button, true);
    try {
      const result = await api("/auth/resend-verification", { method: "POST", auth: false, json: { email: address.toLowerCase() }, signal });
      sessionStorage.setItem(PENDING_EMAIL_KEY, address.toLowerCase());
      toast({ type: "success", title: "On its way", body: result.message });
    } catch (error) {
      if (error.status === 422) showFieldErrors(form, error.fieldErrors);
      else showError(error, { lock: button });
    } finally {
      busy(button, false);
    }
  });
}
