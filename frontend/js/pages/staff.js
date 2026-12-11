import { stagger, toast } from "../../assets/motion.js";
import { api, fetchAllCourses } from "../api.js";
import { $, $$, debounce, element, html, icon, plural, render } from "../dom.js";
import {
  busy, clearErrors, errorState, field, filterItems, formValues, loading, removeItem, showError, showFieldErrors,
  stateBlock,
} from "../ui.js";

const CODE_PATTERN = /^[A-Z]{3}[0-9]{3}$/;

export function show(view, { params, signal }) {
  const courses = new Map();
  let query = "";

  render(view, html`
    <div class="page">
      <header class="page-head">
        <div>
          <p class="eyebrow">Registrars and admins</p>
          <h1>Staff desk</h1>
          <p class="page-head__sub" id="staff-count" role="status" aria-live="polite"></p>
        </div>
        <button class="btn btn--primary" type="button" id="new-course">${icon("i-plus")}<span class="btn__label">New course</span></button>
      </header>
      <div class="toolbar">
        <div class="input-wrap search">
          ${icon("i-search")}
          <label class="visually-hidden" for="staff-search">Search courses</label>
          <input class="input" id="staff-search" type="search" placeholder="Search by code, name, lecturer or tag" autocomplete="off" spellcheck="false">
        </div>
      </div>
      <div id="desk">${tableSkeleton()}</div>
    </div>

    <dialog class="dialog" id="course-dialog" aria-labelledby="course-dialog-title">
      <form class="form" id="course-form" method="dialog" novalidate>
        <header class="dialog__head">
          <h2 class="h3" id="course-dialog-title">New course</h2>
          <button class="btn btn--ghost btn--icon" type="button" data-close aria-label="Close">${icon("i-x")}</button>
        </header>
        <div class="form__grid">
          ${field({ name: "code", label: "Code", prefix: "course", hint: "Three capital letters and three digits, like PHY262.", attrs: 'required maxlength="6" autocomplete="off" spellcheck="false" autocapitalize="characters"' })}
          <fieldset class="field segmented-field" data-field="credits">
            <legend class="field__label">Credits</legend>
            <div class="segmented">
              <label><input type="radio" name="credits" value="1"><span>1</span></label>
              <label><input type="radio" name="credits" value="2" checked><span>2</span></label>
              <label><input type="radio" name="credits" value="3"><span>3</span></label>
            </div>
            <p class="field__error" id="course-credits-error" hidden></p>
          </fieldset>
          <div class="form__wide">${field({ name: "name", label: "Course name", prefix: "course", attrs: 'required maxlength="70" autocomplete="off"' })}</div>
          <div class="form__wide">${field({ name: "lecturer", label: "Lecturer", iconName: "i-user", prefix: "course", attrs: 'required maxlength="50" autocomplete="off"' })}</div>
          <div class="form__wide">
            ${field({ name: "tags", label: "Tags", iconName: "i-tag", prefix: "course", hint: "Separate with commas. Saved in lower case, without repeats.", attrs: 'autocomplete="off" spellcheck="false"' })}
            <ul class="chips tag-list tag-preview" id="tag-preview" aria-label="Tags that will be saved"></ul>
          </div>
        </div>
        <footer class="dialog__foot">
          <button class="btn btn--ghost" type="button" data-close>Cancel</button>
          <button class="btn btn--primary" type="submit" value="save">${icon("i-check")}<span class="btn__label">Save course</span></button>
        </footer>
      </form>
    </dialog>

    <dialog class="dialog dialog--small" id="delete-dialog" aria-labelledby="delete-title" aria-describedby="delete-body">
      <div class="dialog__body">
        <h2 class="h3" id="delete-title">Delete this course?</h2>
        <p id="delete-body"></p>
      </div>
      <footer class="dialog__foot">
        <button class="btn btn--ghost" type="button" data-close>Keep it</button>
        <button class="btn btn--danger" type="button" id="delete-confirm">${icon("i-trash")}<span class="btn__label">Delete course</span></button>
      </footer>
    </dialog>

    <dialog class="dialog" id="roster-dialog" aria-labelledby="roster-title">
      <header class="dialog__head">
        <h2 class="h3" id="roster-title">Roster</h2>
        <button class="btn btn--ghost btn--icon" type="button" data-close aria-label="Close">${icon("i-x")}</button>
      </header>
      <div class="dialog__body" id="roster-body"></div>
    </dialog>`);

  const desk = $("#desk", view);
  const count = $("#staff-count", view);
  const courseDialog = $("#course-dialog", view);
  const courseForm = $("#course-form", view);
  const deleteDialog = $("#delete-dialog", view);
  const rosterDialog = $("#roster-dialog", view);
  let editing = null;   // the course being edited, or null for a new one
  let deleting = null;
  let opener = null;    // where focus returns when a dialog closes

  for (const dialog of [courseDialog, deleteDialog, rosterDialog]) {
    $$("[data-close]", dialog).forEach((button) => button.addEventListener("click", () => dialog.close()));
    dialog.addEventListener("close", () => opener?.isConnected && opener.focus());
    // A click on the backdrop (outside the dialog box) closes it, like Escape does.
    dialog.addEventListener("click", (event) => { if (event.target === dialog) dialog.close(); });
  }
  signal.addEventListener("abort", () => { for (const d of [courseDialog, deleteDialog, rosterDialog]) if (d.open) d.close(); });

  async function load() {
    render(desk, tableSkeleton());
    try {
      const list = await fetchAllCourses({ signal, orderBy: "code" });
      courses.clear();
      for (const course of list) courses.set(course.id, course);
      draw();
      const editId = Number(params.get("edit"));
      if (courses.has(editId)) openCourseDialog(courses.get(editId));
      else if (params.get("new")) openCourseDialog(null);
      if (params.size) history.replaceState(null, "", "#/staff");
    } catch (error) {
      if (error.name !== "AbortError") errorState(desk, error, load);
    }
  }

  function draw() {
    if (!courses.size) {
      count.textContent = "";
      render(desk, stateBlock({
        art: "desk", title: "No courses yet",
        body: "Add the first course and students can start enrolling straight away.",
        action: html`<button class="btn btn--primary" type="button" data-new>${icon("i-plus")}Add the first course</button>`,
      }));
      $("[data-new]", desk).addEventListener("click", (event) => { opener = event.currentTarget; openCourseDialog(null); });
      return;
    }
    render(desk, html`
      <div class="table-wrap">
        <table class="course-table">
          <caption class="visually-hidden">All courses</caption>
          <thead><tr><th scope="col">Code</th><th scope="col">Course</th><th scope="col">Lecturer</th>
            <th scope="col">Credits</th><th scope="col">Tags</th><th scope="col"><span class="visually-hidden">Actions</span></th></tr></thead>
          <tbody id="course-rows">${[...courses.values()].map(row)}</tbody>
        </table>
      </div>
      <div id="staff-no-match" hidden></div>`);
    stagger($$("#course-rows tr", desk).slice(0, 15));
    applySearch(false);
  }

  function row(course) {
    return html`
      <tr data-course-id="${course.id}">
        <td data-label="Code"><span class="ticket__code">${course.code}</span></td>
        <th scope="row" data-label="Course">${course.name}</th>
        <td data-label="Lecturer">${course.lecturer}</td>
        <td data-label="Credits" class="mono">${course.credits}</td>
        <td data-label="Tags">${course.tags.length ? html`<ul class="chips tag-list">${course.tags.map((t) => html`<li class="tag">${t}</li>`)}</ul>` : html`<span class="muted">None</span>`}</td>
        <td class="row-actions">
          <button class="btn btn--small" type="button" data-action="edit">${icon("i-pencil")}<span>Edit</span><span class="visually-hidden"> ${course.code}</span></button>
          <button class="btn btn--small" type="button" data-action="roster">${icon("i-user")}<span>Roster</span><span class="visually-hidden"> of ${course.code}</span></button>
          <button class="btn btn--small btn--danger-outline" type="button" data-action="delete">${icon("i-trash")}<span>Delete</span><span class="visually-hidden"> ${course.code}</span></button>
        </td>
      </tr>`;
  }

  function matches(course) {
    const q = query.toLowerCase();
    return !q || [course.code, course.name, course.lecturer, ...course.tags].some((v) => v.toLowerCase().includes(q));
  }

  function applySearch(animate = true) {
    const rows = $$("#course-rows tr", desk);
    if (!rows.length) return;
    const keep = (tr) => matches(courses.get(Number(tr.dataset.courseId)));
    if (animate) filterItems(rows, keep); else rows.forEach((tr) => { tr.hidden = !keep(tr); });
    const shown = rows.filter((tr) => !tr.hidden).length;
    count.textContent = shown === rows.length ? plural(rows.length, "course") : `${shown} of ${plural(rows.length, "course")} match`;
    const none = $("#staff-no-match", desk);
    none.hidden = shown > 0;
    if (!shown) render(none, stateBlock({ art: "search", title: "No courses match", body: `Nothing for "${query}".` }));
  }

  $("#staff-search", view).addEventListener("input", debounce((event) => { query = event.target.value.trim(); applySearch(); }, 140));

  $("#new-course", view).addEventListener("click", (event) => { opener = event.currentTarget; openCourseDialog(null); });

  desk.addEventListener("click", (event) => {
    const button = event.target.closest("button[data-action]");
    if (!button) return;
    const course = courses.get(Number(button.closest("tr").dataset.courseId));
    opener = button;
    if (button.dataset.action === "edit") openCourseDialog(course);
    if (button.dataset.action === "delete") openDeleteDialog(course);
    if (button.dataset.action === "roster") openRoster(course);
  });

  // ---------------------------------------------------------------- create / edit

  const tagsInput = $("#course-tags", courseForm);
  const codeInput = $("#course-code", courseForm);
  const parseTags = (text) => [...new Set(text.split(",").map((t) => t.trim().toLowerCase()).filter(Boolean))];
  const previewTags = () => render($("#tag-preview", courseForm), html`${parseTags(tagsInput.value).map((t) => html`<li class="tag pop">${t}</li>`)}`);
  tagsInput.addEventListener("input", previewTags);
  codeInput.addEventListener("input", () => {
    const at = codeInput.selectionStart;
    codeInput.value = codeInput.value.toUpperCase();
    codeInput.setSelectionRange(at, at);
  });

  function openCourseDialog(course) {
    editing = course;
    clearErrors(courseForm);
    courseForm.reset();
    $("#course-dialog-title", courseDialog).textContent = course ? `Edit ${course.code}` : "New course";
    $('button[type="submit"] .btn__label', courseForm).textContent = course ? "Save changes" : "Add course";
    if (course) {
      courseForm.elements.code.value = course.code;
      courseForm.elements.name.value = course.name;
      courseForm.elements.lecturer.value = course.lecturer;
      courseForm.elements.tags.value = course.tags.join(", ");
      for (const radio of courseForm.elements.credits) radio.checked = Number(radio.value) === course.credits;
    }
    previewTags();
    courseDialog.showModal();
    codeInput.focus();
  }

  courseForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    clearErrors(courseForm);
    const values = formValues(courseForm);
    const body = {
      code: values.code.toUpperCase(), name: values.name, lecturer: values.lecturer,
      credits: Number(values.credits), tags: parseTags(courseForm.elements.tags.value),
    };
    const problems = {};
    if (!CODE_PATTERN.test(body.code)) problems.code = "Use three capital letters then three digits, like PHY262.";
    if (!body.name) problems.name = "Give the course a name.";
    if (!body.lecturer) problems.lecturer = "Who teaches it?";
    if (showFieldErrors(courseForm, problems)) return;

    const button = $('button[type="submit"]', courseForm);
    busy(button, true);
    try {
      const saved = editing
        ? await api(`/courses/${editing.id}`, { method: "PUT", json: body, signal })
        : await api("/courses/", { method: "POST", json: body, signal });
      const isNew = !editing;
      courses.set(saved.id, saved);
      courseDialog.close();
      placeRow(saved, isNew);
      toast({ type: "success", title: isNew ? "Course added" : "Course updated", body: `${saved.code} ${saved.name} is ${isNew ? "now in the catalogue" : "up to date"}.` });
    } catch (error) {
      if (error.status === 409) showFieldErrors(courseForm, { code: `Another course already uses ${body.code}.` });
      else if (error.status === 422 && showFieldErrors(courseForm, {
        ...error.fieldErrors,
        ...(error.fieldErrors.code ? { code: "Use three capital letters then three digits, like PHY262." } : {}),
      })) { /* shown by the fields */ }
      else showError(error, { lock: button });
    } finally {
      busy(button, false);
    }
  });

  function placeRow(course, isNew) {
    const body = $("#course-rows", desk);
    if (!body) { draw(); return; }
    const fresh = element(html`<table><tbody>${row(course)}</tbody></table>`).querySelector("tr");
    const existing = $(`tr[data-course-id="${course.id}"]`, body);
    if (existing) existing.replaceWith(fresh);
    else {
      // Keep the table in code order.
      const after = $$("tr", body).find((tr) => courses.get(Number(tr.dataset.courseId)).code > course.code);
      body.insertBefore(fresh, after || null);
    }
    fresh.classList.add("row-flash");
    if (isNew) fresh.scrollIntoView({ block: "nearest" });
    opener = $(`[data-action="edit"]`, fresh);
    opener.focus();
    applySearch(false);
  }

  // ---------------------------------------------------------------- delete

  function openDeleteDialog(course) {
    deleting = course;
    render($("#delete-body", deleteDialog), html`<strong>${course.code} ${course.name}</strong> will be removed from the catalogue.
      Everyone enrolled is unenrolled and its assignment submissions are deleted. This can't be undone.`);
    deleteDialog.showModal();
    $("[data-close]", deleteDialog).focus();   // the safe choice gets focus first
  }

  $("#delete-confirm", deleteDialog).addEventListener("click", async (event) => {
    const button = event.currentTarget;
    const course = deleting;
    busy(button, true);
    try {
      await api(`/courses/${course.id}`, { method: "DELETE", signal });
    } catch (error) {
      if (error.status !== 404) { busy(button, false); showError(error, { lock: button }); return; }
    }
    busy(button, false);
    courses.delete(course.id);
    const tr = $(`tr[data-course-id="${course.id}"]`, desk);
    const neighbour = tr?.nextElementSibling || tr?.previousElementSibling;
    opener = neighbour ? $('[data-action="edit"]', neighbour) : $("#new-course", view);
    deleteDialog.close();
    if (tr) await removeItem(tr);
    toast({ type: "success", title: "Course deleted", body: `${course.code} is gone from the catalogue.` });
    if (!courses.size) draw(); else applySearch(false);
  });

  // ---------------------------------------------------------------- roster

  async function openRoster(course) {
    $("#roster-title", rosterDialog).textContent = `${course.code} roster`;
    const body = $("#roster-body", rosterDialog);
    render(body, loading("Loading the roster…", html`<div class="roster-skeleton" aria-hidden="true">
      ${[1, 2, 3].map(() => html`<div class="skeleton skeleton-line"></div>`)}</div>`));
    rosterDialog.showModal();
    try {
      const students = await api(`/courses/${course.id}/students`, { signal });
      if (!students.length) {
        render(body, stateBlock({ art: "desk", title: "No one yet", body: `Nobody has enrolled in ${course.name} so far.` }));
        return;
      }
      render(body, html`
        <p class="muted">${plural(students.length, "student")} enrolled in ${course.name}.</p>
        <ul class="roster">${students.map((s) => html`
          <li class="roster__item">
            <span class="avatar avatar--small" aria-hidden="true"><span class="avatar__initials">${s.name.split(/\s+/).slice(0, 2).map((p) => p[0]?.toUpperCase()).join("")}</span></span>
            <span><strong>${s.name}</strong><br><span class="muted">${s.email}</span></span>
            <span class="roster__meta mono">L${s.level} · ${s.track}</span>
          </li>`)}</ul>`);
      stagger($$(".roster__item", body));
    } catch (error) {
      if (error.name !== "AbortError") errorState(body, error, () => openRoster(course));
    }
  }

  load();
}

function tableSkeleton() {
  return loading("Loading courses…", html`<div class="table-skeleton" aria-hidden="true">
    ${[1, 2, 3, 4, 5].map(() => html`<div class="table-skeleton__row"><span class="skeleton sk-code"></span>
      <span class="skeleton skeleton-line"></span><span class="skeleton skeleton-line sk-half"></span><span class="skeleton sk-button"></span></div>`)}</div>`);
}
