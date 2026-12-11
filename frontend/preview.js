import { BACKGROUNDS, applyBackground, followPointer } from "./assets/backgrounds.js";
import { confetti, countUp, countUpWhenVisible, reducedMotion, stagger, swap, toast } from "./assets/motion.js";

const ICON = (name) => `<svg class="icon" aria-hidden="true"><use href="assets/icons.svg#${name}"/></svg>`;

const COURSES = [
  { code: "PHY262", name: "Computational Physics", lecturer: "Dr. Akyana", credits: 3, tags: ["python", "lab"] },
  { code: "MAT201", name: "Calculus II", lecturer: "Dr. Boateng", credits: 2, tags: ["core", "maths"] },
  { code: "CSC110", name: "Introduction to Python", lecturer: "Dr. Mensah", credits: 1, tags: ["python", "core", "intro"] },
];

function ticketHTML(course, { enrolled = false, semester = 2 } = {}) {
  const pips = [1, 2, 3].map((n) => `<i class="${n <= course.credits ? "on" : ""}"></i>`).join("");
  return `
  <article class="ticket" aria-label="${course.code} ${course.name}">
    <div class="ticket__paper">
      <div class="ticket__head">
        <span class="ticket__code">${course.code}</span>
        <span class="ticket__credits" aria-label="${course.credits} credits">${pips}<span>${course.credits} cr</span></span>
      </div>
      <div class="ticket__body">
        <h4 class="ticket__title">${course.name}</h4>
        <p class="ticket__meta">${ICON("i-user")}${course.lecturer}</p>
        <div class="chips">${course.tags.map((t) => `<span class="tag">${t}</span>`).join("")}</div>
      </div>
      <div class="ticket__stub">
        <span class="mono">SEM ${semester}</span>
        ${enrolled
          ? `<button class="btn btn--small" type="button">${ICON("i-minus")}Drop</button>`
          : `<button class="btn btn--primary btn--small" type="button" data-enroll>${ICON("i-check")}Enrol</button>`}
      </div>
    </div>
    ${enrolled ? '<span class="stamp-mark" aria-hidden="true">Enrolled</span>' : ""}
  </article>`;
}

function skeletonTicketHTML() {
  return `
  <article class="ticket ticket--skeleton" aria-hidden="true">
    <div class="ticket__paper">
      <div class="ticket__head"><span class="skeleton" style="width:72px;height:28px"></span><span class="skeleton" style="width:54px;height:12px"></span></div>
      <div class="ticket__body">
        <div class="skeleton skeleton-line" style="width:78%;height:1.2em"></div>
        <div class="skeleton skeleton-line" style="width:45%"></div>
        <div class="row"><span class="skeleton" style="width:52px;height:22px;border-radius:99px"></span><span class="skeleton" style="width:40px;height:22px;border-radius:99px"></span></div>
      </div>
      <div class="ticket__stub"><span class="skeleton" style="width:48px;height:12px"></span><span class="skeleton" style="width:84px;height:36px"></span></div>
    </div>
  </article>`;
}

// ---------------------------------------------------------------- background, view and motion switches

const pageBg = document.getElementById("page-bg");
applyBackground(pageBg, "mesh");
followPointer(pageBg);

document.getElementById("bg-picker").addEventListener("change", (event) => {
  applyBackground(pageBg, event.target.value);
});

document.getElementById("motion-picker").addEventListener("change", (event) => {
  document.documentElement.dataset.motion = event.target.value;
});

const focusView = document.getElementById("focus-view");
const compareView = document.getElementById("compare-view");
document.getElementById("view-picker").addEventListener("change", async (event) => {
  const compare = event.target.value === "compare";
  if (compare && !compareView.childElementCount) buildCompare();
  pageBg.hidden = compare;
  await swap(compare ? focusView : compareView, compare ? compareView : focusView, { direction: compare ? 1 : -1 });
  if (!compare) document.documentElement.dataset.theme = BACKGROUNDS[pageBg.dataset.bg].theme;
  else document.documentElement.dataset.theme = "paper";
});

function buildCompare() {
  const template = document.getElementById("mini-sample");
  for (const [key, { label, theme }] of Object.entries(BACKGROUNDS)) {
    const panel = document.createElement("section");
    panel.className = "compare-panel";
    panel.dataset.theme = theme;
    panel.setAttribute("aria-label", label);
    panel.append(template.content.cloneNode(true));
    panel.querySelector(".label").textContent = label;
    panel.querySelector(".slot-ticket").innerHTML = ticketHTML(COURSES[0]);
    panel.querySelector("input").setAttribute("aria-label", `Search courses (${label})`);
    panel.querySelector(".field__label").remove();
    const layer = panel.querySelector(".bg");
    applyBackground(layer, key, panel);
    if (key === "spotlight") followPointer(layer, panel);
    panel.querySelector("[data-pick]").addEventListener("click", () => {
      document.querySelector(`#bg-picker input[value="${key}"]`).click();
      document.querySelector('#view-picker input[value="focus"]').click();
      toast({ type: "success", title: `${label} it is`, body: "Showing the full preview with this background." });
    });
    compareView.append(panel);
  }
}

// ---------------------------------------------------------------- identity

const PALETTE = [
  ["Paper", "--bg", "#F6F0E4", "page"], ["Index card", "--surface", "#FFFBF3", "cards, inputs"],
  ["Ink", "--ink", "#1D2B2A", "text 12.9:1"], ["Stamp", "--stamp", "#B93A14", "primary 5.5:1"],
  ["Marigold", "--marigold", "#F2B33D", "highlight, focus"], ["Sage", "--sage", "#2B6B52", "success 6.1:1"],
  ["Danger", "--danger", "#B42318", "errors 6.4:1"], ["Sky", "--sky", "#CFE6E3", "info tint"],
];
// The identity palette is shown with fixed colours, so it reads the same on every background.
document.getElementById("palette").innerHTML = PALETTE.map(([name, , hex, use]) => `
  <div class="swatch">
    <div class="swatch__chip" style="background:${hex};color:${["Ink", "Stamp", "Sage", "Danger"].includes(name) ? "#FFFBF3" : "#1D2B2A"}">${name}</div>
    <div class="swatch__meta"><span class="mono">${hex}</span>${use}</div>
  </div>`).join("");

const ICON_NAMES = ["book", "cap", "search", "tag", "check", "x", "alert", "clock", "upload", "user", "mail", "lock",
  "arrow-right", "plus", "sliders", "logout", "calendar", "sparkle", "eye", "refresh", "pencil", "trash", "image", "layers"];
document.getElementById("icons-grid").innerHTML = ICON_NAMES
  .map((n) => `<figure>${ICON(`i-${n}`)}<figcaption>${n}</figcaption></figure>`).join("");

// ---------------------------------------------------------------- components

const tickets = document.getElementById("tickets");
tickets.innerHTML = ticketHTML(COURSES[0]) + ticketHTML(COURSES[1], { enrolled: true }) + ticketHTML(COURSES[2]);
stagger(tickets.children);
tickets.addEventListener("click", (event) => {
  const button = event.target.closest("[data-enroll]");
  if (button) enrollTicket(button);
});

function enrollTicket(button) {
  const card = button.closest(".ticket");
  button.outerHTML = `<button class="btn btn--small" type="button">${ICON("i-minus")}Drop</button>`;
  const mark = document.createElement("span");
  mark.className = "stamp-mark stamp-in";
  mark.setAttribute("aria-hidden", "true");
  mark.textContent = "Enrolled";
  card.append(mark);
  confetti(mark);
  toast({ type: "success", title: `You’re in ${card.querySelector(".ticket__code").textContent}`, body: "Find it under My courses." });
}

const loading = document.getElementById("loading-demo");
function loadDemo() {
  loading.innerHTML = skeletonTicketHTML();
  setTimeout(() => {
    loading.innerHTML = ticketHTML(COURSES[2]);
    stagger(loading.children);
  }, reducedMotion() ? 300 : 1600);
}
loadDemo();

// ---------------------------------------------------------------- demos

const demos = {
  "toast-success": () => toast({ type: "success", title: "Saved", body: "Your profile is up to date." }),
  "toast-409": () => toast({ type: "error", title: "That email is taken", body: "An account already uses ama@uni.edu. Try logging in, or use another address." }),
  "toast-403": () => toast({ type: "error", title: "Check your inbox first", body: "Confirm your email with the link we sent, then log in. Need a new link?" }),
  "toast-429": () => toast({ type: "wait", title: "Slow down a little", body: "Too many attempts.", countdown: 42 }),
  reload: loadDemo,
  stagger: () => stagger(document.getElementById("mini-tickets").children),
  count: () => document.querySelectorAll("#counter-stats [data-count-to]").forEach((el) => countUp(el, Number(el.dataset.countTo))),
  navigate: async () => {
    const a = document.getElementById("screen-a"), b = document.getElementById("screen-b");
    const forward = !a.hidden;
    await swap(forward ? a : b, forward ? b : a, { direction: forward ? 1 : -1 });
    document.getElementById("device-url").textContent = forward ? "/app/#/courses/PHY262" : "/app/#/courses";
  },
  enroll: (button) => {
    const badge = document.getElementById("success-badge");
    const text = document.getElementById("success-text");
    button.setAttribute("aria-busy", "true");
    button.disabled = true;
    button.querySelector(".icon").outerHTML = '<svg class="spinner" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9"/></svg>';
    button.querySelector(".btn__label").textContent = "Enrolling…";
    setTimeout(() => {
      badge.hidden = false;
      badge.classList.remove("pop"); void badge.offsetWidth; badge.classList.add("pop");
      const tick = badge.querySelector(".tick-draw");
      tick.classList.remove("tick-draw"); void tick.offsetWidth; tick.classList.add("tick-draw");
      text.innerHTML = "<strong>You’re enrolled in PHY262.</strong> See you in the lab.";
      confetti(badge);
      button.removeAttribute("aria-busy");
      button.disabled = false;
      button.querySelector(".spinner").outerHTML = ICON("i-refresh");
      button.querySelector(".btn__label").textContent = "Do it again";
    }, reducedMotion() ? 200 : 900);
  },
  "enroll-hero": (button) => { confetti(button); toast({ type: "success", title: "You’re in!", body: "That’s the celebration students see when they enrol." }); },
};
document.addEventListener("click", (event) => {
  const button = event.target.closest("[data-demo]");
  if (button) demos[button.dataset.demo]?.(button);
});

countUpWhenVisible(document);

// Deep links for comparing and sharing: preview.html?bg=grain&view=compare&motion=reduced
const params = new URLSearchParams(location.search);
for (const [name, picker] of [["bg", "bg-picker"], ["view", "view-picker"], ["motion", "motion-picker"]]) {
  const value = params.get(name);
  const input = value && document.querySelector(`#${picker} input[value="${CSS.escape(value)}"]`);
  if (input && !input.checked) input.click();
}
