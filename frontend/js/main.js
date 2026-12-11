import { applyBackground, BACKGROUNDS, followPointer } from "../assets/backgrounds.js";
import { swap, toast } from "../assets/motion.js";
import { api } from "./api.js";
import { $, $$, html, icon, render } from "./dom.js";
import * as session from "./session.js";
import { stateBlock } from "./ui.js";

import * as checkEmail from "./pages/check-email.js";
import * as courses from "./pages/courses.js";
import * as landing from "./pages/landing.js";
import * as login from "./pages/login.js";
import * as myCourses from "./pages/my-courses.js";
import * as profile from "./pages/profile.js";
import * as register from "./pages/register.js";
import * as staff from "./pages/staff.js";
import * as verify from "./pages/verify.js";

// access: "any" | "guest" (logged-out only) | "user" (logged in) | "student" | "staff"
const ROUTES = {
  "/": { page: landing, title: "Welcome", access: "any" },
  "/register": { page: register, title: "Create your account", access: "guest" },
  "/check-email": { page: checkEmail, title: "Check your email", access: "any" },
  "/verify": { page: verify, title: "Verify your email", access: "any" },
  "/login": { page: login, title: "Log in", access: "guest" },
  "/courses": { page: courses, title: "Course catalogue", access: "any" },
  "/my-courses": { page: myCourses, title: "My courses", access: "student" },
  "/profile": { page: profile, title: "Profile", access: "user" },
  "/staff": { page: staff, title: "Staff desk", access: "staff" },
};
const ORDER = Object.keys(ROUTES);

const main = $("#main");
let currentView = main.querySelector(".view");
let currentPath = null;
let controller = null;
let firstRender = true;

export function homeFor(user = session.user()) {
  if (!user) return "/";
  return session.isStaff(user) ? "/staff" : "/courses";
}

/** Go to an app path such as "/login?next=%2Fcourses". replace: don't add a history entry. */
export function navigate(path, { replace = false } = {}) {
  const hash = `#${path}`;
  if (location.hash === hash) { route(); return; }
  if (replace) { history.replaceState(null, "", hash); route(); } else location.hash = hash;
}

/** Only paths of this app are allowed as ?next= targets, so a link can't bounce someone elsewhere. */
export function safeNext(next) {
  if (typeof next !== "string" || !next.startsWith("/") || next.startsWith("//")) return null;
  const path = next.split("?")[0];
  return ROUTES[path] && ROUTES[path].access !== "guest" ? next : null;
}

function parseHash() {
  const hash = location.hash.startsWith("#/") ? location.hash.slice(1) : "/";
  const [path, query = ""] = hash.split("?");
  return { path: path.replace(/\/+$/, "") || "/", params: new URLSearchParams(query), full: hash };
}

function allowed(access, user) {
  if (access === "user") return !!user;
  if (access === "student") return user?.role === "student";
  if (access === "staff") return session.isStaff(user);
  return true;
}

async function route() {
  const { path, params, full } = parseHash();
  const routeInfo = ROUTES[path];
  const user = session.user();

  if (routeInfo && routeInfo.access === "guest" && user) { navigate(homeFor(user), { replace: true }); return; }
  if (routeInfo && ["user", "student", "staff"].includes(routeInfo.access) && !user) {
    navigate(`/login?next=${encodeURIComponent(full)}`, { replace: true });
    return;
  }

  controller?.abort();
  controller = new AbortController();
  for (const leftover of $$(".view", main)) if (leftover !== currentView) leftover.remove();

  const view = document.createElement("section");
  view.className = "view";
  view.hidden = true;
  main.append(view);

  let title;
  if (!routeInfo) {
    title = "Page not found";
    render(view, html`<div class="page page--narrow">${stateBlock({
      art: "search", title: "This page wandered off", level: 1,
      body: "The link may be old or mistyped. The course catalogue is a good place to start.",
      action: html`<a class="btn btn--primary" href="#/courses">${icon("i-book")}Browse courses</a>`,
    })}</div>`);
  } else if (!allowed(routeInfo.access, user)) {
    title = routeInfo.title;
    const forStaff = routeInfo.access === "staff";
    render(view, html`<div class="page page--narrow">${stateBlock({
      art: "lock", level: 1, title: forStaff ? "This desk is for staff" : "This page is for students",
      body: forStaff ? "Registrars and admins manage courses here." : "Log in with a student account to see your courses.",
      action: html`<a class="btn btn--primary" href="#${homeFor(user)}">${icon("i-arrow-right")}Take me back</a>`,
    })}</div>`);
  } else {
    title = routeInfo.title;
    try {
      routeInfo.page.show(view, { params, signal: controller.signal, user, navigate, path, safeNext, homeFor });
    } catch (error) {
      console.error(error);
      render(view, stateBlock({ art: "error", tone: "error", title: "This page couldn't load", body: "Please reload and try again." }));
    }
  }

  document.title = `${title} · Roll Call`;
  updateNav(path);
  closeMenu();

  const previous = currentView;
  currentView = view;
  const direction = ORDER.indexOf(path) >= ORDER.indexOf(currentPath) ? 1 : -1;
  currentPath = path;
  if (firstRender || !previous) {
    previous?.remove();
    view.hidden = false;
    firstRender = false;
    return;
  }
  window.scrollTo({ top: 0 });
  await swap(previous, view, { direction });
  previous.remove();
  // Move focus to the new page's heading, so keyboard and screen reader users start at the top of it.
  const heading = view.querySelector("h1");
  if (heading && view.isConnected) {
    heading.tabIndex = -1;
    heading.focus({ preventScroll: true });
  }
}

// ---------------------------------------------------------------- header navigation

function navLinks(user) {
  if (!user) return [["/courses", "Courses", "i-book"], ["/login", "Log in", "i-lock"], ["/register", "Register", "i-sparkle", true]];
  if (session.isStaff(user)) return [["/courses", "Courses", "i-book"], ["/staff", "Staff desk", "i-layers"], ["/profile", "Account", "i-user"]];
  return [["/courses", "Courses", "i-book"], ["/my-courses", "My courses", "i-calendar"], ["/profile", "Profile", "i-user"]];
}

function updateNav(path = parseHash().path) {
  const user = session.user();
  render($("#nav-links"), html`
    ${navLinks(user).map(([href, label, iconName, primary]) => html`
      <li><a class="${primary ? "btn btn--primary btn--small" : "nav-link"}" href="#${href}"
             ${path === href ? html`aria-current="page"` : ""}>${icon(iconName)}<span>${label}</span></a></li>`)}
    ${user ? html`<li><button class="nav-link" type="button" id="logout">${icon("i-logout")}<span>Log out</span></button></li>` : ""}`);
  $("#logout")?.addEventListener("click", () => {
    session.end("logout");
  });
}

const navToggle = $("#nav-toggle");
const siteNav = $("#site-nav");
function closeMenu() {
  navToggle.setAttribute("aria-expanded", "false");
  siteNav.classList.remove("is-open");
}
navToggle.addEventListener("click", () => {
  const open = navToggle.getAttribute("aria-expanded") !== "true";
  navToggle.setAttribute("aria-expanded", String(open));
  siteNav.classList.toggle("is-open", open);
  if (open) $("a, button", siteNav)?.focus();
});

// ---------------------------------------------------------------- display settings (background + motion)

const pageBg = $("#page-bg");
const settingsButton = $("#settings-button");
const settingsPanel = $("#settings-panel");
const THEME_COLOURS = { paper: "#F6F0E4", night: "#13201E" };

function setBackground(name, { save = true } = {}) {
  const key = applyBackground(pageBg, name);
  document.documentElement.dataset.bg = key;
  $('meta[name="theme-color"]').content = THEME_COLOURS[BACKGROUNDS[key].theme];
  for (const radio of $$('input[name="background"]', settingsPanel)) radio.checked = radio.value === key;
  if (save) try { localStorage.setItem("rollcall.background", key); } catch { /* private mode: not remembered */ }
}
setBackground(document.documentElement.dataset.bg || "grain", { save: false });
followPointer(pageBg);

settingsPanel.addEventListener("change", (event) => {
  if (event.target.name === "background") setBackground(event.target.value);
  if (event.target.id === "calm-motion") {
    const calm = event.target.checked;
    if (calm) document.documentElement.dataset.motion = "reduced";
    else delete document.documentElement.dataset.motion;
    try { localStorage.setItem("rollcall.motion", calm ? "reduced" : "full"); } catch { /* not remembered */ }
  }
});
$("#calm-motion").checked = document.documentElement.dataset.motion === "reduced";

function setSettingsOpen(open, { focusButton = false } = {}) {
  settingsPanel.hidden = !open;
  settingsButton.setAttribute("aria-expanded", String(open));
  if (open) ($('input[name="background"]:checked', settingsPanel) || $("input", settingsPanel)).focus();
  else if (focusButton) settingsButton.focus();
}
settingsButton.addEventListener("click", () => setSettingsOpen(settingsPanel.hidden));
document.addEventListener("keydown", (event) => {
  if (event.key !== "Escape") return;
  if (!settingsPanel.hidden) setSettingsOpen(false, { focusButton: true });
  else if (siteNav.classList.contains("is-open")) { closeMenu(); navToggle.focus(); }
});
document.addEventListener("pointerdown", (event) => {
  if (!settingsPanel.hidden && !settingsPanel.contains(event.target) && !settingsButton.contains(event.target)) setSettingsOpen(false);
});
settingsPanel.addEventListener("focusout", (event) => {
  if (event.relatedTarget && !settingsPanel.contains(event.relatedTarget) && event.relatedTarget !== settingsButton) setSettingsOpen(false);
});

// ---------------------------------------------------------------- page-wide behaviour

// The skip link must not change the hash (that would be read as a route).
$("#skip-link").addEventListener("click", (event) => {
  event.preventDefault();
  main.focus();
  main.scrollIntoView();
});

// A file dropped anywhere but a drop zone would make the browser navigate away to show it.
for (const type of ["dragover", "drop"]) addEventListener(type, (event) => event.preventDefault());

addEventListener("hashchange", () => {
  if (location.hash === "" || location.hash.startsWith("#/")) route();
});

addEventListener("rollcall:session", (event) => {
  const { reason } = event.detail;
  if (reason === "user") { updateNav(); return; }
  const { path, full } = parseHash();
  const needsLogin = ["user", "student", "staff"].includes(ROUTES[path]?.access);
  if (reason === "logout") {
    toast({ type: "success", title: "You're logged out", body: "See you next time.", duration: 3500 });
    navigate("/");
  } else {
    toast({ type: "info", title: "Please log in again", body: "Your session ended, so we kept your details safe by logging you out.", duration: 7000 });
    if (needsLogin) navigate(`/login?next=${encodeURIComponent(full)}`, { replace: true });
    else updateNav();
  }
});

async function start() {
  // A token from earlier in this tab: check it still works and learn who it belongs to.
  if (session.token()) {
    try { session.setUser(await api("/users/me")); } catch { /* 401 already logged out; otherwise keep the cached account */ }
  }
  updateNav();
  route();
}

start();
