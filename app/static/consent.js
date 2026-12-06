(function () {
  var KEY = "klivas_consent_v";
  var POLICY = "2026-11-26";

  function read() {
    try { return JSON.parse(localStorage.getItem(KEY) || "null"); }
    catch (e) { return null; }
  }

  function write(payload) {
    try { localStorage.setItem(KEY, JSON.stringify(payload)); } catch (e) {}
  }

  function regionHint() {
    try { return (navigator.language || "").slice(0, 2); } catch (e) { return ""; }
  }

  function post(action, categories) {
    return fetch("/api/consent", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action: action, categories: categories, region: regionHint() }),
    }).then(function (r) { return r.json(); });
  }

  function ensureStyles() {
    if (document.getElementById("klivas-consent-style")) return;
    var s = document.createElement("style");
    s.id = "klivas-consent-style";
    s.textContent = [
      "#klivas-consent{position:fixed;left:16px;right:16px;bottom:16px;z-index:9999;max-width:560px;margin:0 auto;",
      "background:var(--modal-bg,var(--paper-solid));border:1px solid var(--line);border-radius:18px;padding:16px 18px;",
      "box-shadow:0 18px 40px color-mix(in srgb,#000 18%,transparent);color:var(--ink)}",
      "#klivas-consent h2{margin:0 0 8px;font-size:16px}",
      "#klivas-consent p{margin:0 0 12px;color:var(--muted);font-size:13px;line-height:1.45}",
      "#klivas-consent .row{display:flex;flex-wrap:wrap;gap:8px}",
      "#klivas-consent button{min-height:40px;border-radius:12px;border:1px solid var(--line);background:var(--paper-solid);",
      "color:var(--ink);padding:0 14px;font:inherit;cursor:pointer}",
      "#klivas-consent button.primary{background:var(--accent);border-color:var(--accent);color:#fff}",
      "#klivas-consent .prefs{margin:8px 0 12px;font-size:13px}",
      "#klivas-consent label{display:flex;gap:8px;align-items:center;margin:6px 0}",
      "#klivas-consent[hidden]{display:none!important}",
    ].join("");
    document.head.appendChild(s);
  }

  function catsFromForm(acceptAll, reject) {
    if (acceptAll) return { necessary: true, preferences: true, analytics: true, marketing: true };
    if (reject) return { necessary: true, preferences: false, analytics: false, marketing: false };
    return {
      necessary: true,
      preferences: !!(document.getElementById("c-pref") && document.getElementById("c-pref").checked),
      analytics: !!(document.getElementById("c-an") && document.getElementById("c-an").checked),
      marketing: !!(document.getElementById("c-mkt") && document.getElementById("c-mkt").checked),
    };
  }

  function saveAndClose(el, action, categories) {
    post(action, categories).then(function (res) {
      write({ v: POLICY, c: res.categories, t: Date.now() });
      el.hidden = true;
    });
  }

  function mount() {
    ensureStyles();
    var el = document.getElementById("klivas-consent");
    if (el) return el;
    el = document.createElement("div");
    el.id = "klivas-consent";
    el.hidden = true;
    el.innerHTML = [
      "<h2>Cookies и конфиденциальность</h2>",
      "<p>Необходимые cookies нужны для входа и безопасности. Предпочтения (тема) — по желанию. Аналитика и маркетинг по умолчанию выключены. ",
      "<a href='/privacy'>Политика</a> · <a href='/legal/regions'>Регионы (EU/US)</a></p>",
      "<div class='prefs' id='klivas-consent-prefs' hidden>",
      "<label><input type='checkbox' checked disabled> Necessary (обязательные)</label>",
      "<label><input type='checkbox' id='c-pref'> Preferences (тема)</label>",
      "<label><input type='checkbox' id='c-an'> Analytics</label>",
      "<label><input type='checkbox' id='c-mkt'> Marketing</label>",
      "<div class='row' style='margin-top:10px'><button type='button' class='primary' data-act='save'>Сохранить</button></div>",
      "</div>",
      "<div class='row' id='klivas-consent-main'>",
      "<button type='button' class='primary' data-act='accept_all'>Принять</button>",
      "<button type='button' data-act='reject'>Отклонить</button>",
      "<button type='button' data-act='configure'>Настроить</button>",
      "</div>",
    ].join("");
    document.body.appendChild(el);
    el.addEventListener("click", function (e) {
      var btn = e.target.closest("button[data-act]");
      if (!btn) return;
      var act = btn.getAttribute("data-act");
      if (act === "configure") {
        document.getElementById("klivas-consent-prefs").hidden = false;
        document.getElementById("klivas-consent-main").hidden = true;
        return;
      }
      if (act === "accept_all") return saveAndClose(el, "accept_all", catsFromForm(true, false));
      if (act === "reject") return saveAndClose(el, "reject", catsFromForm(false, true));
      if (act === "save") return saveAndClose(el, "custom", catsFromForm(false, false));
    });
    return el;
  }

  function open() { mount().hidden = false; }

  function boot() {
    if (navigator.globalPrivacyControl) {
      post("gpc_opt_out", { necessary: true, preferences: true, analytics: false, marketing: false }).then(function (res) {
        write({ v: POLICY, c: res.categories, t: Date.now(), gpc: true });
      });
      return;
    }
    var existing = read();
    if (existing && existing.v === POLICY) return;
    open();
  }

  window.KlivasConsent = { open: open, read: read };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
