import { api } from "../api.js";
import { $, html, icon, render } from "../dom.js";
import {
  bindPasswordToggles, busy, clearErrors, EMAIL_PATTERN, field, formAlert, formValues, showError, showFieldErrors,
} from "../ui.js";

export const PENDING_EMAIL_KEY = "rollcall.pending-email";

const TRACKS = ["Applied Mathematics", "Computational Physics", "Biophotonics", "Material Science"];
const LEVELS = [["100", "Level 100"], ["200", "Level 200"], ["300", "Level 300"]];

export function show(view, { navigate, signal }) {
  render(view, html`
    <div class="page split">
      <div class="split__main">
        <p class="eyebrow">New student</p>
        <h1>Create your account</h1>
        <form class="panel form" id="register-form" novalidate>
          <div class="form__grid">
            ${field({ name: "name", label: "Full name", iconName: "i-user", attrs: 'autocomplete="name" required minlength="3" maxlength="50"' })}
            ${field({ name: "email", label: "Email", type: "email", iconName: "i-mail", attrs: 'autocomplete="email" required maxlength="70" spellcheck="false"' })}
            ${field({ name: "password", label: "Password", type: "password", iconName: "i-lock", hint: "At least 8 characters.", attrs: 'autocomplete="new-password" required minlength="8" maxlength="128"' })}
            ${field({ name: "age", label: "Age", type: "number", attrs: 'inputmode="numeric" required min="1" max="119"' })}
            <div class="form__wide">
              ${field({ name: "program", label: "Programme", iconName: "i-cap", hint: "For example: BSc Physics.", attrs: 'required maxlength="100" autocomplete="off"' })}
            </div>
            ${field({ name: "track", label: "Track", options: [["", "Choose a track"], ...TRACKS.map((t) => [t, t])], attrs: "required" })}
            ${field({ name: "level", label: "Level", value: "300", options: LEVELS, attrs: "required" })}
          </div>
          <p class="form__note">${icon("i-lock")}Pick your track and level carefully: after sign-up, only an admin can change them.</p>
          <div class="form__actions">
            <button class="btn btn--primary" type="submit">${icon("i-sparkle")}<span class="btn__label">Create account</span></button>
            <p class="muted">Already registered? <a href="#/login">Log in</a></p>
          </div>
        </form>
      </div>
      <aside class="split__aside" aria-label="What happens next">
        <ol class="receipt receipt--compact">
          <li class="receipt__line"><span class="receipt__no mono">01</span><div><h2 class="h4">Fill this in</h2><p>Your details go straight to the registry.</p></div></li>
          <li class="receipt__line"><span class="receipt__no mono">02</span><div><h2 class="h4">Check your inbox</h2><p>We email you a link to confirm it's you.</p></div></li>
          <li class="receipt__line"><span class="receipt__no mono">03</span><div><h2 class="h4">Log in and enrol</h2><p>Then the whole catalogue is yours.</p></div></li>
        </ol>
      </aside>
    </div>`);

  const form = $("#register-form", view);
  bindPasswordToggles(form);
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    clearErrors(form);
    const values = formValues(form);
    const problems = validate(values);
    if (showFieldErrors(form, problems)) return;

    const button = $('button[type="submit"]', form);
    busy(button, true);
    try {
      await api("/auth/register", {
        method: "POST", auth: false, signal,
        json: { ...values, email: values.email.toLowerCase(), age: Number(values.age) },
      });
      sessionStorage.setItem(PENDING_EMAIL_KEY, values.email.toLowerCase());
      navigate("/check-email");
    } catch (error) {
      if (error.name === "AbortError") return;
      if (error.status === 409) {
        showFieldErrors(form, { email: "An account with this email already exists." });
        formAlert(form, {
          title: "You might already have an account",
          body: "Log in with this email, or ask for a new verification link if you never confirmed it.",
          extra: html`<p class="form-alert__links"><a href="#/login">Log in</a> · <a href="#/check-email" data-resend-email>Resend the link</a></p>`,
        });
        $("[data-resend-email]", form).addEventListener("click", () => sessionStorage.setItem(PENDING_EMAIL_KEY, values.email.toLowerCase()));
      } else if (error.status === 422 && showFieldErrors(form, error.fieldErrors)) {
        // shown next to the fields
      } else {
        showError(error, { lock: button });
      }
    } finally {
      busy(button, false);
    }
  });
}

function validate(values) {
  const problems = {};
  if (values.name.length < 3) problems.name = values.name ? "Use at least 3 characters." : "Tell us your name.";
  if (!EMAIL_PATTERN.test(values.email)) problems.email = values.email ? "Enter a valid email address, like name@university.edu." : "We need your email to send the link.";
  if (values.password.length < 8) problems.password = values.password ? `That's ${values.password.length} characters: use at least 8.` : "Choose a password.";
  const age = Number(values.age);
  if (!values.age || !Number.isInteger(age) || age < 1 || age > 119) problems.age = "Enter your age as a whole number.";
  if (!values.program) problems.program = "Tell us your programme.";
  if (!values.track) problems.track = "Choose your track.";
  return problems;
}

