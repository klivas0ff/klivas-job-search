(function () {
  function el(tag, attrs, text) {
    var node = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (k) { node.setAttribute(k, attrs[k]); });
    if (text) node.textContent = text;
    return node;
  }

  function mount(target) {
    if (!target) return;
    fetch("/api/auth/me").then(function (r) { return r.json(); }).then(function (me) {
      if (!me.auth_enabled) return;
      var box = el("div", { class: "auth-chrome", id: "auth-chrome" });
      if (me.user) {
        var menu = el("details", { class: "auth-menu" });
        var sum = el("summary", { class: "auth-summary" });
        if (me.user.picture) {
          var img = el("img", { src: me.user.picture, alt: "", width: "28", height: "28", class: "auth-avatar" });
          sum.appendChild(img);
        } else {
          sum.appendChild(el("span", { class: "auth-avatar fallback" }, (me.user.name || me.user.email || "?").slice(0, 1).toUpperCase()));
        }
        menu.appendChild(sum);
        var list = el("div", { class: "auth-menu-panel" });
        list.appendChild(el("a", { href: "/account" }, "Аккаунт"));
        var cookies = el("a", { href: "#" }, "Cookies");
        cookies.addEventListener("click", function (e) {
          e.preventDefault();
          if (window.KlivasConsent) window.KlivasConsent.open();
        });
        list.appendChild(cookies);
        list.appendChild(el("a", { href: "/auth/logout" }, "Выйти"));
        menu.appendChild(list);
        box.appendChild(menu);
      } else {
        box.appendChild(el("a", { class: "auth-login", href: "/login" }, "Войти"));
      }
      target.appendChild(box);
    }).catch(function () {});
  }

  window.KlivasAuthChrome = { mount: mount };
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", function () {
      mount(document.getElementById("auth-slot") || document.querySelector(".themes"));
    });
  } else {
    mount(document.getElementById("auth-slot") || document.querySelector(".themes"));
  }
})();
