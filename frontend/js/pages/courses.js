import { stagger, toast } from "../../assets/motion.js";
import { api, fetchAllCourses } from "../api.js";
import { $, $$, debounce, html, icon, plural, render } from "../dom.js";
import { isStaff } from "../session.js";
import {
  busy, celebrate, errorState, filterItems, loading, setTicketState, showError, skeletonTickets, stateBlock, ticket,
} from "../ui.js";

export function show(view, { params, user, signal }) {
  const role = !user ? "guest" : isStaff(user) ? "staff" : "student";
  const state = {
    courses: new Map(),
    enrolled: new Set(),
    query: params.get("q") || "",
    tags: new Set((params.get("tag") || "").split(",").map((t) => t.trim().toLowerCase()).filter(Boolean)),
    semester: 2,
  };

  render(view, html`
    <div class="page">
      <header class="page-head">
        <div>
          <p class="eyebrow">${role === "student" ? "Pick your courses" : "Everything on offer"}</p>
          <h1>Course catalogue</h1>
          <p class="page-head__sub" id="result-count" role="status" aria-live="polite"></p>
        </div>
        ${role === "student" ? html`
          <fieldset class="segmented" id="semester-picker">
            <legend>Enrol for semester</legend>
            <span class="segmented__caption" aria-hidden="true">Semester</span>
            <label><input type="radio" name="semester" value="1"><span>1</span></label>
            <label><input type="radio" name="semester" value="2" checked><span>2</span></label>
          </fieldset>` : ""}
      </header>

      <div class="toolbar">
        <div class="input-wrap search">
          ${icon("i-search")}
          <label class="visually-hidden" for="course-search">Search courses</label>
          <input class="input" id="course-search" type="search" placeholder="Search by name, code or lecturer"
                 value="${state.query}" autocomplete="off" spellcheck="false">
        </div>
        <div class="chips tag-filter" id="tag-filter" role="group" aria-label="Filter by tag"></div>
      </div>

      <div id="catalogue">${loading("Loading courses…", html`<div class="ticket-grid">${skeletonTickets(6)}</div>`)}</div>
    </div>`);

  const catalogue = $("#catalogue", view);
  const search = $("#course-search", view);
  const tagFilter = $("#tag-filter", view);
  const count = $("#result-count", view);

  async function load() {
    render(catalogue, loading("Loading courses…", html`<div class="ticket-grid">${skeletonTickets(6)}</div>`));
    try {
      const [courses, mine] = await Promise.all([
        fetchAllCourses({ signal, orderBy: "code" }),
        role === "student" && user.student_id ? api(`/student/${user.student_id}/courses`, { signal }) : [],
      ]);
      state.courses = new Map(courses.map((course) => [course.id, course]));
      state.enrolled = new Set(mine.map((course) => course.id));
      draw();
    } catch (error) {
      if (error.name === "AbortError") return;
      count.textContent = "";
      errorState(catalogue, error, load);
    }
  }

  function draw() {
    const courses = [...state.courses.values()];
    if (!courses.length) {
      count.textContent = "";
      render(catalogue, stateBlock({
        art: "desk", title: "The catalogue is empty for now",
        body: role === "staff" ? "Add the first course and it will appear here for students." : "Courses appear here as soon as the registry adds them. Check back soon.",
        action: role === "staff" ? html`<a class="btn btn--primary" href="#/staff?new=1">${icon("i-plus")}Add a course</a>` : "",
      }));
      tagFilter.replaceChildren();
      return;
    }
    render(catalogue, html`
      <div class="ticket-grid" id="course-grid">
        ${courses.map((course) => ticket(course, { action: role, enrolled: state.enrolled.has(course.id), semester: state.semester }))}
      </div>
      <div id="no-match" hidden></div>`);
    drawTags(courses);
    applyFilters({ animate: false });
    stagger($$(".ticket:not([hidden])", catalogue).slice(0, 12));
  }

  function drawTags(courses) {
    const tags = [...new Set(courses.flatMap((c) => c.tags))].sort();
    for (const tag of [...state.tags]) if (!tags.includes(tag)) state.tags.delete(tag);
    render(tagFilter, html`
      <button class="chip" type="button" data-tag="" aria-pressed="${String(state.tags.size === 0)}">All</button>
      ${tags.map((tag) => html`<button class="chip" type="button" data-tag="${tag}" aria-pressed="${String(state.tags.has(tag))}">${icon("i-tag")}${tag}</button>`)}`);
  }

  function matches(course) {
    const q = state.query.toLowerCase();
    const text = !q || [course.name, course.code, course.lecturer, ...course.tags].some((v) => v.toLowerCase().includes(q));
    // Like the API's ?tag= filter: a course matches if it has any of the chosen tags.
    const tagged = state.tags.size === 0 || course.tags.some((t) => state.tags.has(t));
    return text && tagged;
  }

  function applyFilters({ animate = true } = {}) {
    const cards = $$(".ticket", catalogue);
    if (!cards.length) return;
    const keep = (card) => matches(state.courses.get(Number(card.dataset.courseId)));
    if (animate) filterItems(cards, keep);
    else for (const card of cards) card.hidden = !keep(card);

    const shown = cards.filter((card) => !card.hidden).length;
    const total = cards.length;
    count.textContent = shown === total ? `${plural(total, "course")} on offer` : `${shown} of ${plural(total, "course")} match`;

    const noMatch = $("#no-match", catalogue);
    noMatch.hidden = shown > 0;
    if (!shown) {
      render(noMatch, stateBlock({
        art: "search", title: "No courses match",
        body: state.query ? `Nothing for "${state.query}"${state.tags.size ? " with those tags" : ""}. Try fewer words or another tag.` : "No course has those tags yet.",
        action: html`<button class="btn btn--highlight" type="button" data-clear>${icon("i-refresh")}Clear filters</button>`,
      }));
      $("[data-clear]", noMatch).addEventListener("click", () => {
        state.query = ""; search.value = ""; state.tags.clear();
        drawTags([...state.courses.values()]);
        applyFilters();
        syncUrl();
        search.focus();
      });
    }
  }

  // Keep the filters in the address, so a filtered view can be bookmarked or shared (without a reload).
  function syncUrl() {
    const query = new URLSearchParams();
    if (state.query) query.set("q", state.query);
    if (state.tags.size) query.set("tag", [...state.tags].join(","));
    const hash = `#/courses${query.size ? `?${query}` : ""}`;
    if (location.hash !== hash) history.replaceState(null, "", hash);
  }

  search.addEventListener("input", debounce(() => {
    state.query = search.value.trim();
    applyFilters();
    syncUrl();
  }, 140));

  tagFilter.addEventListener("click", (event) => {
    const chip = event.target.closest("[data-tag]");
    if (!chip) return;
    const tag = chip.dataset.tag;
    if (!tag) state.tags.clear();
    else if (state.tags.has(tag)) state.tags.delete(tag);
    else state.tags.add(tag);
    for (const other of $$("[data-tag]", tagFilter)) {
      other.setAttribute("aria-pressed", String(other.dataset.tag ? state.tags.has(other.dataset.tag) : state.tags.size === 0));
    }
    applyFilters();
    syncUrl();
  });

  $("#semester-picker", view)?.addEventListener("change", (event) => {
    state.semester = Number(event.target.value);
    for (const label of $$("[data-semester-label]", catalogue)) label.textContent = `SEM ${state.semester}`;
  });

  catalogue.addEventListener("click", async (event) => {
    const button = event.target.closest("button[data-action]");
    if (!button) return;
    const card = button.closest(".ticket");
    const course = state.courses.get(Number(card.dataset.courseId));
    if (button.dataset.action === "enroll") await enroll(card, course, button);
    if (button.dataset.action === "drop") await drop(card, course, button);
  });

  async function enroll(card, course, button) {
    busy(button, true);
    try {
      await api(`/courses/${course.id}/enroll`, { method: "POST", json: { student_id: user.student_id, semester: state.semester }, signal });
      markEnrolled(card, course, true);
      celebrate(card, button);
      toast({ type: "success", title: "You're in!", body: `${course.code} ${course.name} is on your list for semester ${state.semester}.` });
    } catch (error) {
      if (error.status === 409) {
        markEnrolled(card, course, true);
        toast({ type: "info", title: "Already on your list", body: `You were enrolled in ${course.code} already.` });
      } else {
        busy(button, false);
        showError(error, { lock: button });
      }
    }
  }

  async function drop(card, course, button) {
    busy(button, true);
    try {
      await api(`/courses/${course.id}/enroll/${user.student_id}`, { method: "DELETE", signal });
      markEnrolled(card, course, false);
      toast({ type: "success", title: "Dropped", body: `${course.code} is off your list. You can enrol again any time.` });
    } catch (error) {
      if (error.status === 404 && /not enrolled/i.test(error.detail)) {
        markEnrolled(card, course, false);
      } else {
        busy(button, false);
        showError(error, { lock: button });
      }
    }
  }

  function markEnrolled(card, course, enrolled) {
    if (enrolled) state.enrolled.add(course.id); else state.enrolled.delete(course.id);
    setTicketState(card, course, { action: "student", enrolled, semester: state.semester });
    $("[data-action]", card)?.focus();   // the old button is gone: keep keyboard focus on this card
  }

  load();
}
