(function (global) {
  function closeAll(except) {
    document.querySelectorAll(".ds-select-wrap").forEach((wrap) => {
      if (except && wrap === except) return;
      const btn = wrap.querySelector(".ds-select-btn");
      const menu = wrap.querySelector(".ds-menu");
      if (btn) btn.setAttribute("aria-expanded", "false");
      if (menu) menu.hidden = true;
    });
  }

  function labelFor(select) {
    const multi = select.multiple || select.dataset.multi === "1";
    if (multi) {
      const picked = [...select.options].filter((o) => o.selected).map((o) => o.textContent.trim());
      return picked.length ? picked.join(", ") : (select.dataset.placeholder || "Выбрать");
    }
    const opt = select.options[select.selectedIndex];
    return opt ? opt.textContent.trim() : (select.dataset.placeholder || "Выбрать");
  }

  function buildMenu(select, menu) {
    const multi = select.multiple || select.dataset.multi === "1";
    menu.innerHTML = "";
    [...select.options].forEach((opt, idx) => {
      const li = document.createElement("li");
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "ds-option";
      btn.setAttribute("role", "option");
      btn.setAttribute("aria-selected", opt.selected ? "true" : "false");
      if (multi) {
        btn.innerHTML = `<input type="checkbox" tabindex="-1" ${opt.selected ? "checked" : ""}><span></span>`;
        btn.querySelector("span").textContent = opt.textContent;
      } else {
        btn.textContent = opt.textContent;
      }
      btn.addEventListener("click", (e) => {
        e.preventDefault();
        e.stopPropagation();
        if (multi) {
          opt.selected = !opt.selected;
          btn.setAttribute("aria-selected", opt.selected ? "true" : "false");
          const box = btn.querySelector("input");
          if (box) box.checked = opt.selected;
          select.dispatchEvent(new Event("change", { bubbles: true }));
          const trigger = select._dsBtn;
          if (trigger) trigger.textContent = labelFor(select);
        } else {
          select.selectedIndex = idx;
          select.dispatchEvent(new Event("change", { bubbles: true }));
          const trigger = select._dsBtn;
          if (trigger) trigger.textContent = labelFor(select);
          closeAll();
        }
      });
      li.appendChild(btn);
      menu.appendChild(li);
    });
  }

  function enhance(select) {
    if (!select || select.dataset.dsEnhanced === "1") return select._dsWrap;
    select.dataset.dsEnhanced = "1";
    select.classList.add("ds-select-native");
    const wrap = document.createElement("div");
    wrap.className = "ds-select-wrap";
    select.parentNode.insertBefore(wrap, select);
    wrap.appendChild(select);
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "ds-select-btn";
    btn.setAttribute("aria-haspopup", "listbox");
    btn.setAttribute("aria-expanded", "false");
    btn.textContent = labelFor(select);
    const menu = document.createElement("ul");
    menu.className = "ds-menu";
    menu.setAttribute("role", "listbox");
    menu.hidden = true;
    if (select.multiple || select.dataset.multi === "1") menu.dataset.multi = "1";
    wrap.appendChild(btn);
    wrap.appendChild(menu);
    select._dsBtn = btn;
    select._dsMenu = menu;
    select._dsWrap = wrap;
    btn.addEventListener("click", (e) => {
      e.preventDefault();
      e.stopPropagation();
      const open = btn.getAttribute("aria-expanded") === "true";
      closeAll();
      if (!open) {
        buildMenu(select, menu);
        menu.hidden = false;
        btn.setAttribute("aria-expanded", "true");
      }
    });
    select.addEventListener("change", () => {
      btn.textContent = labelFor(select);
    });
    return wrap;
  }

  function enhanceAll(root) {
    (root || document).querySelectorAll("select[data-ds], select.ds-select").forEach(enhance);
  }

  function selectedValues(select) {
    return [...select.options].filter((o) => o.selected).map((o) => o.value);
  }

  document.addEventListener("click", () => closeAll());
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") closeAll();
  });

  global.DsSelect = { enhance, enhanceAll, selectedValues, labelFor, closeAll };
})(window);
