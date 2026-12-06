(function (global) {
  const THEMES = [
    ["sand", "Sand", "#c45c26", "#f7f1ea"],
    ["porcelain", "Porcelain", "#0071e3", "#f5f5f7"],
    ["graphite", "Graphite", "#2997ff", "#0b0c0f"],
    ["moss", "Moss", "#3f6f4a", "#eef3ea"]
  ];
  const ALLOWED = new Set(THEMES.map(([id]) => id));
  const DEFAULT_THEME = "sand";

  function baseTheme() {
    let id = localStorage.getItem("js-theme") || DEFAULT_THEME;
    if (!ALLOWED.has(id)) {
      id = DEFAULT_THEME;
      localStorage.setItem("js-theme", id);
    }
    return id;
  }

  function applyTheme(surface) {
    const root = document.documentElement;
    root.setAttribute("data-theme", baseTheme());
    root.setAttribute("data-surface", surface || "vacancies");
    root.removeAttribute("data-mirror");
    localStorage.removeItem("js-theme-mirror");
    return baseTheme();
  }

  function themeMeta(id) {
    return THEMES.find(([tid]) => tid === id) || THEMES[0];
  }

  function closeMenus(except) {
    document.querySelectorAll(".theme-menu").forEach((menu) => {
      if (except && menu === except) return;
      menu.hidden = true;
    });
    document.querySelectorAll(".theme-trigger").forEach((btn) => {
      if (except && btn.nextElementSibling === except) return;
      btn.setAttribute("aria-expanded", "false");
    });
  }

  function paintSwitcher(box, surface) {
    if (!box) return;
    applyTheme(surface);
    const cur = baseTheme();
    const [, label, accent] = themeMeta(cur);
    box.classList.add("theme-switch");
    box.innerHTML =
      `<button type="button" class="theme-trigger" aria-haspopup="listbox" aria-expanded="false">` +
      `<span class="theme-swatch" style="background:${accent}"></span>` +
      `<span class="theme-trigger-label">Тема</span>` +
      `<span class="theme-caret" aria-hidden="true"></span>` +
      `</button>` +
      `<ul class="theme-menu" role="listbox" hidden></ul>`;
    const trigger = box.querySelector(".theme-trigger");
    const menu = box.querySelector(".theme-menu");
    menu.innerHTML = THEMES.map(([id, name, color]) =>
      `<li><button type="button" class="theme-option${id === cur ? " on" : ""}" data-theme="${id}" role="option" aria-selected="${id === cur}">` +
      `<span class="theme-swatch" style="background:${color}"></span>` +
      `<span>${name}</span>` +
      `</button></li>`
    ).join("");
    trigger.querySelector(".theme-trigger-label").textContent = "Тема · " + label;
    trigger.onclick = (e) => {
      e.preventDefault();
      e.stopPropagation();
      const open = trigger.getAttribute("aria-expanded") === "true";
      closeMenus();
      if (!open) {
        menu.hidden = false;
        trigger.setAttribute("aria-expanded", "true");
      }
    };
    menu.onclick = (e) => {
      const opt = e.target.closest("button[data-theme]");
      if (!opt) return;
      e.preventDefault();
      e.stopPropagation();
      localStorage.setItem("js-theme", opt.dataset.theme);
      document.documentElement.classList.add("theme-anim");
      applyTheme(surface);
      paintSwitcher(box, surface);
      requestAnimationFrame(() => {
        setTimeout(() => document.documentElement.classList.remove("theme-anim"), 320);
      });
    };
  }

  document.addEventListener("click", () => closeMenus());
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") closeMenus();
  });

  global.JobThemes = { THEMES, DEFAULT_THEME, baseTheme, applyTheme, paintSwitcher };
})(window);
