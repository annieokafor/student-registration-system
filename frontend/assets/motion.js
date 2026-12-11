// Motion helpers shared by every page. Each one checks reducedMotion() and does the calm thing instead.

export function reducedMotion() {
  return matchMedia("(prefers-reduced-motion: reduce)").matches
    || document.documentElement.dataset.motion === "reduced";
}

const easeOutCubic = (t) => 1 - Math.pow(1 - t, 3);

/** Count a number up from 0 (or its current value). Uses tabular figures so the width never jitters. */
export function countUp(el, to, { duration = 1400, decimals = 0 } = {}) {
  const format = (n) => n.toLocaleString(undefined, { minimumFractionDigits: decimals, maximumFractionDigits: decimals });
  if (reducedMotion()) { el.textContent = format(to); return; }
  const from = 0;
  const start = performance.now();
  function frame(now) {
    const t = Math.min(1, (now - start) / duration);
    el.textContent = format(from + (to - from) * easeOutCubic(t));
    if (t < 1) requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);
}

/** Start counters ([data-count-to]) inside `root` the first time they scroll into view. */
export function countUpWhenVisible(root = document) {
  const observer = new IntersectionObserver((entries) => {
    for (const entry of entries) {
      if (!entry.isIntersecting) continue;
      observer.unobserve(entry.target);
      const el = entry.target;
      countUp(el, Number(el.dataset.countTo), { decimals: Number(el.dataset.decimals || 0) });
    }
  }, { threshold: 0.4 });
  root.querySelectorAll("[data-count-to]").forEach((el) => observer.observe(el));
}

/** Cards rise and settle one after another. Safe to call again to replay. */
export function stagger(elements) {
  [...elements].forEach((el, i) => {
    el.classList.remove("rise");
    void el.offsetWidth;                       // restart the animation
    el.style.setProperty("--i", i);
    el.style.setProperty("--tilt", `${i % 2 ? 1.4 : -1.2}deg`);
    el.classList.add("rise");
    el.addEventListener("animationend", () => el.classList.remove("rise"), { once: true });
  });
}

/** Animate between two views: the old one lifts away, the new one settles in. */
export async function swap(outgoing, incoming, { direction = 1 } = {}) {
  if (reducedMotion()) {
    outgoing.hidden = true; incoming.hidden = false; return;
  }
  const out = outgoing.animate(
    [{ opacity: 1, transform: "none" }, { opacity: 0, transform: `translateX(${-24 * direction}px) rotate(${-0.6 * direction}deg)` }],
    { duration: 220, easing: "cubic-bezier(0.4, 0, 1, 1)" },
  );
  await out.finished;
  outgoing.hidden = true;
  incoming.hidden = false;
  incoming.animate(
    [{ opacity: 0, transform: `translateX(${32 * direction}px) rotate(${0.8 * direction}deg)` }, { opacity: 1, transform: "none" }],
    { duration: 420, easing: "cubic-bezier(0.22, 1, 0.36, 1)" },
  );
}

// ---------------------------------------------------------------- toasts

const ICONS = { success: "i-check", error: "i-alert", wait: "i-clock", info: "i-sparkle" };

function toastRegion() {
  let region = document.querySelector(".toasts");
  if (!region) {
    region = document.createElement("div");
    region.className = "toasts";
    region.setAttribute("role", "region");
    region.setAttribute("aria-label", "Notifications");
    document.body.append(region);
  }
  return region;
}

function iconHref(name) {
  const base = document.querySelector('meta[name="icons"]')?.content || "assets/icons.svg";
  return `${base}#${name}`;
}

/**
 * Show a toast. type: success | error | wait | info.
 * For a 429, pass `countdown` (seconds): the toast counts down live and says when to try again.
 */
export function toast({ type = "info", title, body = "", duration = 5000, countdown = 0 }) {
  const el = document.createElement("div");
  el.className = `toast toast--${type} toast-in`;
  el.setAttribute("role", type === "error" || type === "wait" ? "alert" : "status");
  el.innerHTML = `
    <span class="toast__icon" aria-hidden="true"><svg class="icon"><use href="${iconHref(ICONS[type] || ICONS.info)}"/></svg></span>
    <div><p class="toast__title"></p><p class="toast__body"></p></div>
    <button class="btn btn--ghost btn--small btn--icon toast__close" type="button" aria-label="Dismiss">
      <svg class="icon" aria-hidden="true"><use href="${iconHref("i-x")}"/></svg></button>
    <span class="toast__bar" aria-hidden="true"></span>`;
  el.querySelector(".toast__title").textContent = title;
  const bodyEl = el.querySelector(".toast__body");
  bodyEl.textContent = body;
  toastRegion().append(el);

  let timer = 0;
  const close = () => {
    clearInterval(timer);
    el.classList.replace("toast-in", "toast-out");
    el.addEventListener("animationend", () => el.remove(), { once: true });
    if (reducedMotion()) el.remove();
  };
  el.querySelector(".toast__close").addEventListener("click", close);

  const total = countdown ? countdown * 1000 : duration;
  const bar = el.querySelector(".toast__bar");
  bar.animate([{ transform: "scaleX(1)" }, { transform: "scaleX(0)" }], { duration: total, easing: "linear", fill: "forwards" });

  if (countdown) {
    const ends = Date.now() + countdown * 1000;
    const render = () => {
      const left = Math.max(0, Math.ceil((ends - Date.now()) / 1000));
      const m = Math.floor(left / 60), s = String(left % 60).padStart(2, "0");
      bodyEl.textContent = left > 0
        ? `${body ? body + " " : ""}You can try again in ${m}:${s}.`
        : "You can try again now.";
      if (left === 0) { clearInterval(timer); setTimeout(close, 2500); }
    };
    render();
    timer = setInterval(render, 1000);
  } else if (duration) {
    setTimeout(close, duration);
  }
  return { close, element: el };
}

// ---------------------------------------------------------------- confetti

const CONFETTI_COLOURS = ["#F2B33D", "#B93A14", "#2B6B52", "#CFE6E3", "#F4A58A", "#1D2B2A"];

/** A burst of paper confetti from the centre of `origin`. Skipped entirely for reduced motion. */
export function confetti(origin, { pieces = 70 } = {}) {
  if (reducedMotion()) return;
  const canvas = document.createElement("canvas");
  canvas.setAttribute("aria-hidden", "true");
  Object.assign(canvas.style, { position: "fixed", inset: "0", width: "100vw", height: "100vh", pointerEvents: "none", zIndex: 60 });
  const dpr = Math.min(2, devicePixelRatio || 1);
  canvas.width = innerWidth * dpr; canvas.height = innerHeight * dpr;
  document.body.append(canvas);
  const ctx = canvas.getContext("2d");
  ctx.scale(dpr, dpr);

  const box = origin.getBoundingClientRect();
  const cx = box.left + box.width / 2, cy = box.top + box.height / 2;
  const bits = Array.from({ length: pieces }, () => {
    const angle = -Math.PI / 2 + (Math.random() - 0.5) * Math.PI * 1.1;
    const speed = 6 + Math.random() * 9;
    return {
      x: cx, y: cy, vx: Math.cos(angle) * speed, vy: Math.sin(angle) * speed,
      w: 5 + Math.random() * 7, h: 3 + Math.random() * 5, r: Math.random() * Math.PI, vr: (Math.random() - 0.5) * 0.4,
      colour: CONFETTI_COLOURS[(Math.random() * CONFETTI_COLOURS.length) | 0], round: Math.random() < 0.25,
    };
  });
  const start = performance.now();
  function frame(now) {
    const t = now - start;
    ctx.clearRect(0, 0, innerWidth, innerHeight);
    for (const b of bits) {
      b.vy += 0.32; b.vx *= 0.985; b.vy *= 0.985;
      b.x += b.vx; b.y += b.vy; b.r += b.vr;
      ctx.save();
      ctx.globalAlpha = Math.max(0, 1 - t / 1600);
      ctx.translate(b.x, b.y); ctx.rotate(b.r);
      ctx.fillStyle = b.colour;
      if (b.round) { ctx.beginPath(); ctx.arc(0, 0, b.h / 1.4, 0, Math.PI * 2); ctx.fill(); }
      else ctx.fillRect(-b.w / 2, -b.h / 2, b.w, b.h * Math.abs(Math.cos(b.r * 1.7)) + 1);
      ctx.restore();
    }
    if (t < 1600) requestAnimationFrame(frame); else canvas.remove();
  }
  requestAnimationFrame(frame);
}
