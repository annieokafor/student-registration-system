import { toast } from "../../assets/motion.js";
import { api } from "../api.js";
import { $, formatDate, html, icon, render } from "../dom.js";
import {
  bindPasswordToggles, busy, clearErrors, EMAIL_PATTERN, errorState, field, formValues, showError, showFieldErrors,
} from "../ui.js";

const MAX_PHOTO_BYTES = 2 * 1024 * 1024;   // the API's limit (MAX_AVATAR_BYTES); checked here too, to save a wasted upload

export function show(view, { user, signal }) {
  const objectUrls = new Set();
  signal.addEventListener("abort", () => { for (const url of objectUrls) URL.revokeObjectURL(url); });
  const keepUrl = (blob) => { const url = URL.createObjectURL(blob); objectUrls.add(url); return url; };

  const isStudent = user.role === "student" && user.student_id;
  render(view, html`
    <div class="page">
      <header class="page-head">
        <div>
          <p class="eyebrow">${isStudent ? `Student no. ${user.student_id}` : `${user.role} account`}</p>
          <h1>${isStudent ? "Profile" : "Your account"}</h1>
        </div>
      </header>
      <div class="profile-grid" id="profile">${isStudent ? skeleton() : ""}</div>
    </div>`);
  const root = $("#profile", view);

  if (!isStudent) { drawStaff(); return; }

  let student = null;

  async function load() {
    render(root, skeleton());
    try {
      student = await api(`/student/${user.student_id}`, { signal });
      drawStudent();
    } catch (error) {
      if (error.name !== "AbortError") errorState(root, error, load);
    }
  }

  // ---------------------------------------------------------------- student layout

  function drawStudent() {
    render(root, html`
      <section class="panel photo-card" aria-labelledby="photo-title">
        <h2 class="h4" id="photo-title">Photo</h2>
        <div class="dropzone" id="dropzone">
          <div class="avatar" id="avatar"><span class="avatar__initials" aria-hidden="true">${initials(student.name)}</span></div>
          <input class="visually-hidden" type="file" id="photo-input" accept="image/jpeg,image/png" aria-describedby="photo-help photo-error">
          <label class="dropzone__target" for="photo-input">
            ${icon("i-upload")}
            <span><strong>Drop a photo here</strong> or <span class="link-like">choose a file</span></span>
          </label>
          <p class="field__hint" id="photo-help">JPEG or PNG, up to 2 MB.</p>
          <p class="field__error" id="photo-error" role="alert" hidden></p>
          <div class="dropzone__actions" id="photo-actions" hidden>
            <button class="btn btn--primary btn--small" type="button" id="photo-upload">${icon("i-upload")}<span class="btn__label">Use this photo</span></button>
            <button class="btn btn--ghost btn--small" type="button" id="photo-cancel">Cancel</button>
          </div>
        </div>
      </section>

      <section class="panel details-card" aria-labelledby="details-title">
        <h2 class="h4" id="details-title">Your details</h2>
        <div id="pending"></div>
        <form class="form" id="details-form" novalidate>
          <div class="form__grid">
            ${field({ name: "name", label: "Full name", value: student.name, iconName: "i-user", prefix: "me", attrs: 'autocomplete="name" required minlength="3" maxlength="50"' })}
            ${field({ name: "age", label: "Age", type: "number", value: student.age, prefix: "me", attrs: 'inputmode="numeric" required min="1" max="119"' })}
            <div class="form__wide">
              ${field({ name: "email", label: "Email", type: "email", value: student.email, iconName: "i-mail", prefix: "me",
                hint: "Changing it? We email a link to the new address. You keep logging in with your current one until you click it.",
                attrs: 'autocomplete="email" required maxlength="70" spellcheck="false"' })}
            </div>
          </div>
          <div class="form__actions"><button class="btn btn--primary" type="submit">${icon("i-check")}<span class="btn__label">Save changes</span></button></div>
        </form>
        <div class="locked">
          <p class="locked__note">${icon("i-lock")}Only an admin can change these. Ask the registry if something is wrong.</p>
          <dl class="facts">
            <div><dt>Programme</dt><dd>${student.program}</dd></div>
            <div><dt>Track</dt><dd>${student.track}</dd></div>
            <div><dt>Level</dt><dd>${student.level}</dd></div>
            <div><dt>Registered</dt><dd>${formatDate(student.registration_date_time)}</dd></div>
          </dl>
        </div>
      </section>

      ${passwordCard()}`);

    drawPending();
    bindDetails();
    bindPhoto();
    bindPassword();
    if (student.profile_picture) loadPhoto();
  }

  function drawPending() {
    const box = $("#pending", root);
    if (!student.pending_email) { box.replaceChildren(); return; }
    render(box, html`
      <div class="notice pop" role="status">
        ${icon("i-mail")}
        <div>
          <p><strong>Confirm your new email.</strong> We sent a link to <strong>${student.pending_email}</strong>.
            Until you click it, you still log in with ${student.email}.</p>
          <button class="btn btn--small" type="button" id="pending-resend">${icon("i-refresh")}<span class="btn__label">Send the link again</span></button>
        </div>
      </div>`);
    $("#pending-resend", box).addEventListener("click", async (event) => {
      const button = event.currentTarget;
      busy(button, true);
      try {
        student = await api(`/student/${user.student_id}`, { method: "PATCH", json: { email: student.pending_email }, signal });
        toast({ type: "success", title: "Sent again", body: `A fresh link is on its way to ${student.pending_email}. Older links no longer work.` });
      } catch (error) {
        showError(error, { lock: button });
      } finally {
        busy(button, false);
      }
    });
  }

  function bindDetails() {
    const form = $("#details-form", root);
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      clearErrors(form);
      const values = formValues(form);
      const problems = {};
      if (values.name.length < 3) problems.name = "Use at least 3 characters.";
      const age = Number(values.age);
      if (!Number.isInteger(age) || age < 1 || age > 119) problems.age = "Enter your age as a whole number.";
      if (!EMAIL_PATTERN.test(values.email)) problems.email = "Enter a valid email address.";
      if (showFieldErrors(form, problems)) return;

      const changes = {};
      if (values.name !== student.name) changes.name = values.name;
      if (age !== student.age) changes.age = age;
      const email = values.email.toLowerCase();
      if (email !== student.email && email !== student.pending_email) changes.email = email;
      if (!Object.keys(changes).length) {
        toast({ type: "info", title: "Nothing to save", body: "Your details are already up to date.", duration: 3000 });
        return;
      }

      const button = $('button[type="submit"]', form);
      busy(button, true);
      try {
        student = await api(`/student/${user.student_id}`, { method: "PATCH", json: changes, signal });
        drawPending();
        $("#me-email", form).value = student.email;
        if (changes.email) {
          toast({ type: "success", title: "Check your new inbox", body: `We sent a confirmation link to ${changes.email}.` });
        } else {
          toast({ type: "success", title: "Saved", body: "Your details are updated." });
        }
        if (changes.name) $(".avatar__initials", root).textContent = initials(student.name);
      } catch (error) {
        if (error.status === 409) showFieldErrors(form, { email: "Another account already uses this email." });
        else if (error.status === 422 && showFieldErrors(form, error.fieldErrors)) { /* shown by the fields */ }
        else showError(error, { lock: button });
      } finally {
        busy(button, false);
      }
    });
  }

  // ---------------------------------------------------------------- photo

  async function loadPhoto() {
    try {
      // The photo needs the Bearer token, so it can't be a plain <img src>: fetch it, then show the blob.
      const response = await api(`/student/${user.student_id}/profile_picture`, { raw: true, signal });
      showAvatar(keepUrl(await response.blob()), "Your profile photo");
    } catch { /* no photo, or it couldn't load: the initials stay */ }
  }

  function showAvatar(url, alt, { pop = false } = {}) {
    const avatar = $("#avatar", root);
    if (!avatar) return;
    const img = document.createElement("img");
    img.src = url;
    img.alt = alt;
    if (pop) img.className = "pop";
    avatar.querySelector("img")?.remove();
    avatar.append(img);
    avatar.classList.add("has-photo");
  }

  function bindPhoto() {
    const zone = $("#dropzone", root);
    const input = $("#photo-input", root);
    const actions = $("#photo-actions", root);
    const errorBox = $("#photo-error", root);
    let chosen = null;
    let previousImage = null;

    const setError = (message) => {
      errorBox.hidden = !message;
      render(errorBox, message ? html`${icon("i-alert")}<span>${message}</span>` : "");
      zone.classList.toggle("is-invalid", !!message);
    };

    async function choose(file) {
      setError("");
      if (!file) return;
      const kind = await sniffImage(file);
      if (!kind) { setError(`"${file.name}" isn't a JPEG or PNG photo. Try another file.`); return; }
      if (file.size > MAX_PHOTO_BYTES) {
        setError(`That photo is ${(file.size / 1024 / 1024).toFixed(1)} MB. Pick one under 2 MB, or shrink it first.`);
        return;
      }
      chosen = file;
      previousImage ??= $("#avatar img", root)?.src || "";
      showAvatar(keepUrl(file), "Preview of your new photo", { pop: true });
      actions.hidden = false;
      zone.classList.add("has-preview");
      $("#photo-upload", root).focus();
    }

    input.addEventListener("change", () => { choose(input.files[0]); input.value = ""; });

    let depth = 0;   // dragenter/leave also fire for child elements: count them so the highlight doesn't flicker
    zone.addEventListener("dragenter", (event) => { event.preventDefault(); depth++; zone.classList.add("is-dragover"); });
    zone.addEventListener("dragleave", () => { if (--depth <= 0) { depth = 0; zone.classList.remove("is-dragover"); } });
    zone.addEventListener("dragover", (event) => { event.preventDefault(); event.dataTransfer.dropEffect = "copy"; });
    zone.addEventListener("drop", (event) => {
      event.preventDefault();
      depth = 0;
      zone.classList.remove("is-dragover");
      choose(event.dataTransfer.files[0]);
    });

    function reset() {
      chosen = null;
      actions.hidden = true;
      zone.classList.remove("has-preview");
    }

    $("#photo-cancel", root).addEventListener("click", () => {
      const avatar = $("#avatar", root);
      if (previousImage) showAvatar(previousImage, "Your profile photo");
      else { avatar.querySelector("img")?.remove(); avatar.classList.remove("has-photo"); }
      previousImage = null;
      reset();
      input.focus();
    });

    $("#photo-upload", root).addEventListener("click", async (event) => {
      const button = event.currentTarget;
      if (!chosen) return;
      const body = new FormData();
      body.append("profile_picture", chosen);
      busy(button, true);
      try {
        student = await api(`/student/${user.student_id}/profile_picture`, { method: "POST", form: body, signal });
        previousImage = null;
        reset();
        toast({ type: "success", title: "Looking sharp", body: "Your new photo is saved." });
        input.focus();
      } catch (error) {
        if (error.status === 413 || error.status === 415 || error.status === 422) setError(error.detail);
        else showError(error, { lock: button });
      } finally {
        busy(button, false);
      }
    });
  }

  // ---------------------------------------------------------------- staff layout

  function drawStaff() {
    render(root, html`
      <section class="panel" aria-labelledby="account-title">
        <h2 class="h4" id="account-title">Account</h2>
        <dl class="facts">
          <div><dt>Email</dt><dd>${user.email}</dd></div>
          <div><dt>Role</dt><dd class="role-badge">${user.role}</dd></div>
          <div><dt>Email confirmed</dt><dd>${user.email_verified ? "Yes" : "Not yet"}</dd></div>
          <div><dt>Member since</dt><dd>${formatDate(user.created_at)}</dd></div>
        </dl>
        <p class="locked__note">${icon("i-lock")}An admin manages staff accounts and roles.</p>
        <a class="btn" href="#/staff">${icon("i-layers")}Open the staff desk</a>
      </section>
      ${passwordCard()}`);
    bindPassword();
  }

  // ---------------------------------------------------------------- password (everyone)

  function passwordCard() {
    return html`
      <section class="panel password-card" aria-labelledby="password-title">
        <h2 class="h4" id="password-title">Change password</h2>
        <form class="form" id="password-form" novalidate>
          ${field({ name: "current_password", label: "Current password", type: "password", prefix: "pw", attrs: 'autocomplete="current-password" required' })}
          ${field({ name: "new_password", label: "New password", type: "password", prefix: "pw", hint: "At least 8 characters.", attrs: 'autocomplete="new-password" required minlength="8" maxlength="128"' })}
          ${field({ name: "confirm", label: "New password, again", type: "password", prefix: "pw", attrs: 'autocomplete="new-password" required' })}
          <div class="form__actions"><button class="btn" type="submit">${icon("i-lock")}<span class="btn__label">Change password</span></button></div>
        </form>
      </section>`;
  }

  function bindPassword() {
    const form = $("#password-form", root);
    bindPasswordToggles(form);
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      clearErrors(form);
      const read = (name) => form.elements[name].value;
      const problems = {};
      if (!read("current_password")) problems.current_password = "Enter your current password.";
      if (read("new_password").length < 8) problems.new_password = "Use at least 8 characters.";
      else if (read("new_password") === read("current_password")) problems.new_password = "Choose a password you aren't using now.";
      if (read("confirm") !== read("new_password")) problems.confirm = "This doesn't match the new password.";
      if (showFieldErrors(form, problems)) return;

      const button = $('button[type="submit"]', form);
      busy(button, true);
      try {
        await api("/users/me/password", { method: "POST", json: { current_password: read("current_password"), new_password: read("new_password") }, signal });
        form.reset();
        toast({ type: "success", title: "Password changed", body: "Use the new one next time you log in." });
      } catch (error) {
        if (error.status === 400) showFieldErrors(form, { current_password: "That isn't your current password." });
        else if (error.status === 422 && showFieldErrors(form, error.fieldErrors)) { /* shown by the fields */ }
        else showError(error, { lock: button });
      } finally {
        busy(button, false);
      }
    });
  }

  load();
}

function initials(name) {
  return name.split(/\s+/).filter(Boolean).slice(0, 2).map((part) => part[0].toUpperCase()).join("");
}

/** Check the file's first bytes, like the API does, rather than trusting its name or type. */
async function sniffImage(file) {
  const bytes = new Uint8Array(await file.slice(0, 8).arrayBuffer());
  if (bytes[0] === 0xff && bytes[1] === 0xd8 && bytes[2] === 0xff) return "jpeg";
  if (bytes[0] === 0x89 && bytes[1] === 0x50 && bytes[2] === 0x4e && bytes[3] === 0x47) return "png";
  return null;
}

function skeleton() {
  return html`
    <div class="loading profile-grid__loading" role="status"><span class="visually-hidden">Loading your profile…</span>
      <div class="panel" aria-hidden="true"><div class="skeleton sk-avatar"></div><div class="skeleton skeleton-line sk-half"></div></div>
      <div class="panel" aria-hidden="true">
        <div class="skeleton skeleton-line sk-title"></div><div class="skeleton sk-input"></div>
        <div class="skeleton sk-input"></div><div class="skeleton sk-input"></div>
      </div>
    </div>`;
}
