// Haku ja kuvaajan tietoruutu. Ei kirjastoja eikä palvelinta: mallilista on tiedostossa models.js.
(() => {
  const root = document.body.dataset.root, home = document.body.dataset.home;
  const input = document.getElementById("q"), list = document.getElementById("hits");
  const clean = (s) => s.toLowerCase().normalize("NFKD").replace(/[^a-z0-9]/g, "");
  let models = null, hits = [], at = -1;

  const load = () => new Promise((done) => {
    if (window.MODELS) return done();
    const s = document.createElement("script");
    s.src = root + "models.js";
    s.onload = done;
    document.head.append(s);
  });
  const ready = async () => {
    await load();
    models ??= window.MODELS.map(([id, name, maker, rank]) =>
      ({ id, name, maker, rank, key: clean(name), all: clean(name + maker) }));
  };
  const find = (text) => {
    const whole = clean(text), words = text.split(/\s+/).map(clean).filter(Boolean);
    if (!whole) return [];
    const score = (m) => m.key === whole ? 0 : m.key.startsWith(whole) ? 1 : m.key.includes(whole) ? 2 : 3;
    return models.filter((m) => words.every((w) => m.all.includes(w)))
      .map((m, i) => [score(m), i, m]).sort((a, b) => a[0] - b[0] || a[1] - b[1]).map((x) => x[2]);
  };
  const url = (m) => `${home}models/${m.id}.html`;
  const mark = (i) => {
    at = i;
    [...list.children].forEach((li, j) => li.setAttribute("aria-selected", j === i));
    if (i >= 0) { input.setAttribute("aria-activedescendant", "hit" + i); list.children[i].scrollIntoView({ block: "nearest" }); }
    else input.removeAttribute("aria-activedescendant");
  };
  const close = () => { list.hidden = true; input.setAttribute("aria-expanded", "false"); mark(-1); };
  const show = async () => {
    await ready();
    hits = find(input.value).slice(0, 12);
    list.replaceChildren(...hits.map((m, i) => {
      const li = document.createElement("li"), small = document.createElement("small");
      li.id = "hit" + i; li.role = "option"; li.append(m.name);
      small.textContent = m.maker + (m.rank ? ` · ${input.dataset.rank} ${m.rank}` : "");
      li.append(small);
      li.onmousedown = (e) => e.preventDefault();
      li.onclick = () => { location.href = url(m); };
      return li;
    }));
    if (!clean(input.value)) return close();
    if (!hits.length) {
      const li = document.createElement("li");
      li.className = "none"; li.role = "option"; li.setAttribute("aria-disabled", "true");
      li.textContent = input.dataset.none;
      list.append(li);
    }
    list.hidden = false; input.setAttribute("aria-expanded", "true"); mark(-1);
  };
  if (input) {
    input.addEventListener("focus", ready, { once: true });
    input.addEventListener("input", show);
    input.addEventListener("blur", close);
    input.addEventListener("keydown", (e) => {
      if (e.key === "Escape") close();
      if (list.hidden || !hits.length) return;
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        e.preventDefault();
        mark((at + (e.key === "ArrowDown" ? 1 : at < 0 ? 0 : -1) + hits.length) % hits.length);
      }
    });
    input.form.addEventListener("submit", async (e) => {
      e.preventDefault();
      if (at >= 0) { location.href = url(hits[at]); return; }
      await show();
      if (hits.length) location.href = url(hits[0]);
    });
  }

  document.querySelectorAll("svg[data-points]").forEach((svg) => {
    const tip = svg.closest("figure").querySelector(".tip"), ring = svg.querySelector(".focus");
    const dots = [...svg.querySelectorAll("circle[data-id]")];
    let near = null;
    const move = (e) => {
      const box = svg.getBoundingClientRect(), k = svg.viewBox.baseVal.width / box.width;
      const x = (e.clientX - box.left) * k, y = (e.clientY - box.top) * k;
      near = null;
      let best = 26;
      for (const d of dots) {
        const r = Math.hypot(d.cx.baseVal.value - x, d.cy.baseVal.value - y);
        if (r < best) { best = r; near = d; }
      }
      tip.hidden = !near; ring.style.display = near ? "" : "none";
      svg.style.cursor = near ? "pointer" : "";
      if (!near) return;
      const cx = near.cx.baseVal.value, cy = near.cy.baseVal.value;
      ring.setAttribute("cx", cx); ring.setAttribute("cy", cy);
      const b = document.createElement("b");
      b.textContent = near.dataset.name;
      tip.replaceChildren(b, near.dataset.info);
      const fig = svg.closest("figure").getBoundingClientRect();
      const left = cx / k + box.left - fig.left, w = fig.width;
      tip.style.left = Math.max(0, Math.min(left + 12, w - tip.offsetWidth)) + "px";
      tip.style.top = box.top - fig.top + cy / k + 14 + "px";
    };
    svg.addEventListener("pointermove", move);
    svg.addEventListener("pointerdown", move);
    svg.addEventListener("pointerleave", (e) => {
      if (e.pointerType === "mouse") { tip.hidden = true; ring.style.display = "none"; }
    });
    svg.addEventListener("click", (e) => {
      if (near && e.pointerType === "mouse") location.href = `${home}models/${near.dataset.id}.html`;
    });
  });
})();

// Kävijälaskuri (GoatCounter) ilman evästeitä ja ulkopuolista koodia. Vain oma verkkotunnus.
// Osoitteesta lähetetään vain polku, jotta hakusanat (?q=) eivät lähde.
(() => {
  if (location.hostname !== "www.capabilityforecast.com" || window.top !== window) return;
  if (navigator.webdriver || navigator.globalPrivacyControl || navigator.doNotTrack === "1") return;
  const data = { p: location.pathname, t: document.title, s: screen.width };
  try {
    const from = new URL(document.referrer);
    if (from.hostname !== location.hostname) data.r = from.origin;
  } catch { /* ei edellistä sivua */ }
  data.rnd = Math.random().toString(36).slice(2, 7);
  navigator.sendBeacon("https://capabilityforecast.goatcounter.com/count?" + new URLSearchParams(data));
})();
