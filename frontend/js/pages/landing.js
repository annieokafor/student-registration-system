import { countUpWhenVisible, stagger } from "../../assets/motion.js";
import { fetchAllCourses } from "../api.js";
import { $, html, icon, render } from "../dom.js";
import { isStaff } from "../session.js";
import { skeletonTickets, ticket } from "../ui.js";

export function show(view, { user, signal }) {
  const actions = !user
    ? html`<a class="btn btn--primary" href="#/register">${icon("i-sparkle")}Create your account</a>
           <a class="btn" href="#/courses">${icon("i-book")}Browse courses</a>`
    : isStaff(user)
      ? html`<a class="btn btn--primary" href="#/staff">${icon("i-layers")}Open the staff desk</a>
             <a class="btn" href="#/courses">${icon("i-book")}See the catalogue</a>`
      : html`<a class="btn btn--primary" href="#/my-courses">${icon("i-calendar")}My courses</a>
             <a class="btn" href="#/courses">${icon("i-book")}Browse courses</a>`;

  render(view, html`
    <div class="page landing">
      <section class="hero">
        <div class="hero__copy">
          <p class="eyebrow">Course registration, without the queue</p>
          <h1>Find your seat.<br><span class="squiggle">Stamp</span> your semester.</h1>
          <p class="hero__lede">Roll Call is where you sign up, browse every course on offer and put your name down,
            in a couple of minutes, from any device.</p>
          <div class="hero__actions">${actions}</div>
        </div>
        <div class="hero__deck" id="deck">${skeletonTickets(3)}</div>
      </section>

      <section class="stats panel" aria-labelledby="stats-title">
        <h2 class="visually-hidden" id="stats-title">The catalogue in numbers</h2>
        <div class="stat"><span class="stat__value" id="stat-courses">–</span><span class="stat__label">courses open</span></div>
        <div class="stat"><span class="stat__value" id="stat-lecturers">–</span><span class="stat__label">lecturers</span></div>
        <div class="stat"><span class="stat__value" id="stat-topics">–</span><span class="stat__label">topics</span></div>
        <div class="stat"><span class="stat__value" id="stat-credits">–</span><span class="stat__label">credits on offer</span></div>
      </section>

      <section class="steps" aria-labelledby="steps-title">
        <h2 id="steps-title">Three stamps and you're in</h2>
        <ol class="receipt">
          <li class="receipt__line"><span class="receipt__no mono">01</span>
            <div><h3>Register</h3><p>Tell us your name, programme, track and level. It takes a minute.</p></div>
            ${icon("i-user", "icon receipt__icon")}</li>
          <li class="receipt__line"><span class="receipt__no mono">02</span>
            <div><h3>Verify your email</h3><p>Click the link we send you, so we know the address is really yours.</p></div>
            ${icon("i-mail", "icon receipt__icon")}</li>
          <li class="receipt__line"><span class="receipt__no mono">03</span>
            <div><h3>Enrol</h3><p>Search the catalogue, filter by topic, and stamp courses onto your list.</p></div>
            ${icon("i-check", "icon receipt__icon")}</li>
        </ol>
      </section>
    </div>`);

  load(view, { user, signal });
}

async function load(view, { user, signal }) {
  let courses;
  try {
    courses = await fetchAllCourses({ signal });
  } catch {
    $("#deck", view).replaceChildren();   // the hero still works without the cards
    return;
  }
  const deck = $("#deck", view);
  if (!deck) return;
  if (courses.length) {
    const action = !user ? "guest" : isStaff(user) ? "staff" : "none";
    render(deck, html`${courses.slice(0, 3).map((course) => ticket(course, { action }))}`);
    stagger(deck.children);
  } else {
    render(deck, html`<div class="panel deck-empty"><p class="eyebrow">Catalogue</p>
      <p>Courses appear here as soon as staff add them.</p></div>`);
  }

  const set = (id, value) => { const el = $(id, view); el.dataset.countTo = value; el.textContent = "0"; };
  set("#stat-courses", courses.length);
  set("#stat-lecturers", new Set(courses.map((c) => c.lecturer.trim().toLowerCase())).size);
  set("#stat-topics", new Set(courses.flatMap((c) => c.tags)).size);
  set("#stat-credits", courses.reduce((sum, c) => sum + c.credits, 0));
  countUpWhenVisible(view);
}
