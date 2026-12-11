// Backgrounds: builds the layer for each option and drives the cursor spotlight.
export const BACKGROUNDS = {
  mesh: { label: "Marigold mesh", theme: "paper" },
  grain: { label: "Paper grain", theme: "paper" },
  quilt: { label: "Campus quilt", theme: "paper" },
  spotlight: { label: "Night study", theme: "night" },
};

const LAYERS = {
  mesh: '<span class="blob"></span><span class="blob"></span><span class="blob"></span><span class="blob"></span>',
  grain: "",
  quilt: '<span class="tiles"></span><span class="shape shape--sun"></span><span class="shape shape--ring"></span><span class="shape shape--square"></span>',
  spotlight: "",
};

/** Fill a .bg element for the given background and set the theme on `themeTarget`. */
export function applyBackground(layer, name, themeTarget = document.documentElement) {
  const key = BACKGROUNDS[name] ? name : "grain";
  layer.dataset.bg = key;
  layer.innerHTML = LAYERS[key];
  themeTarget.dataset.theme = BACKGROUNDS[key].theme;
  return key;
}

/** Make a spotlight layer follow the pointer, eased so it glides rather than jumps. */
export function followPointer(layer, area = window) {
  let x = 50, y = 35, tx = 50, ty = 35, raf = 0;
  const reduced = () => matchMedia("(prefers-reduced-motion: reduce)").matches
    || document.documentElement.dataset.motion === "reduced";
  const rectOf = () => (area === window
    ? { left: 0, top: 0, width: innerWidth, height: innerHeight }
    : area.getBoundingClientRect());
  function tick() {
    const k = reduced() ? 1 : 0.12;
    x += (tx - x) * k; y += (ty - y) * k;
    layer.style.setProperty("--x", `${x.toFixed(2)}%`);
    layer.style.setProperty("--y", `${y.toFixed(2)}%`);
    raf = Math.abs(tx - x) + Math.abs(ty - y) > 0.05 ? requestAnimationFrame(tick) : 0;
  }
  (area === window ? window : area).addEventListener("pointermove", (event) => {
    const r = rectOf();
    tx = ((event.clientX - r.left) / r.width) * 100;
    ty = ((event.clientY - r.top) / r.height) * 100;
    if (!raf) raf = requestAnimationFrame(tick);
  }, { passive: true });
}
