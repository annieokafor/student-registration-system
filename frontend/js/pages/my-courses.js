import { countUp, stagger, toast } from "../../assets/motion.js";
import { api } from "../api.js";
import { $, $$, html, icon, plural, render } from "../dom.js";
import { busy, errorState, loading, removeItem, showError, skeletonTickets, stateBlock, ticket } from "../ui.js";

export function show(view, { user, signal }) {
  const courses = new Map();

  render(view, html`
    <div class="page">
      <header class="page-head">
        <div>
          <p class="eyebrow">Your semester</p>
          <h1>My courses</h1>
        </div>
        <div class="tally panel" id="tally" aria-live="polite">
          <div class="stat"><span class="stat__value" id="tally-courses">0</span><span class="stat__label" id="tally-courses-label">courses</span></div>
          <div class="stat"><span class="stat__value" id="tally-credits">0</span><span class="stat__label" id="tally-credits-label">credits</span></div>
        </div>
      </header>
      <div id="mine">${loading("Loading your courses…", html`<div class="ticket-grid">${skeletonTickets(3)}</div>`)}</div>
    </div>`);

  const box = $("#mine", view);

  async function load() {
    render(box, loading("Loading your courses…", html`<div class="ticket-grid">${skeletonTickets(3)}</div>`));
    try {
      const list = await api(`/student/${user.student_id}/courses`, { signal });
      courses.clear();
      for (const course of list) courses.set(course.id, course);
      draw();
    } catch (error) {
      if (error.name !== "AbortError") errorState(box, error, load);
    }
  }

  function draw() {
    if (!courses.size) { empty(); return; }
    render(box, html`<div class="ticket-grid" id="mine-grid">${[...courses.values()].map((course) => ticket(course, { action: "mine", enrolled: true }))}</div>`);
    stagger($$(".ticket", box));
    tally(true);
  }

  function empty() {
    render(box, stateBlock({
      art: "desk", title: "Your list is empty",
      body: "Nothing stamped yet. Browse the catalogue and enrol in the courses you want this semester.",
      action: html`<a class="btn btn--primary" href="#/courses">${icon("i-book")}Browse the catalogue</a>`,
    }));
    tally(false);
  }

  function tally(animate) {
    const count = courses.size;
    const credits = [...courses.values()].reduce((sum, c) => sum + c.credits, 0);
    const countEl = $("#tally-courses", view), creditsEl = $("#tally-credits", view);
    if (animate) { countUp(countEl, count, { duration: 900 }); countUp(creditsEl, credits, { duration: 1100 }); }
    else { countEl.textContent = count; creditsEl.textContent = credits; }
    $("#tally-courses-label", view).textContent = plural(count, "course").replace(/^\d+ /, "");
    $("#tally-credits-label", view).textContent = plural(credits, "credit").replace(/^\d+ /, "");
  }

  box.addEventListener("click", async (event) => {
    const button = event.target.closest('button[data-action="drop"]');
    if (!button) return;
    const card = button.closest(".ticket");
    const course = courses.get(Number(card.dataset.courseId));
    busy(button, true);
    try {
      await api(`/courses/${course.id}/enroll/${user.student_id}`, { method: "DELETE", signal });
    } catch (error) {
      if (!(error.status === 404 && /not enrolled/i.test(error.detail))) {
        busy(button, false);
        showError(error, { lock: button });
        return;
      }
    }
    courses.delete(course.id);
    // Keep keyboard focus nearby: the next card's button, or the page heading.
    const next = card.nextElementSibling || card.previousElementSibling;
    await removeItem(card);
    toast({ type: "success", title: "Dropped", body: `${course.code} ${course.name} is off your list.` });
    if (!courses.size) {
      empty();
      const heading = $("h1", view);
      heading.tabIndex = -1;
      heading.focus();
      return;
    }
    tally(false);
    $("[data-action]", next)?.focus();
  });

  load();
}
