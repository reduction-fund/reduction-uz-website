// reduction.uz — минимальный JavaScript: мобильное меню и подменю.
// Сайт полностью работает и без JavaScript.
(function () {
    "use strict";

    function ready(fn) {
        if (document.readyState !== "loading") { fn(); } else { document.addEventListener("DOMContentLoaded", fn); }
    }

    ready(function () {
        var toggle = document.querySelector(".nav-toggle");
        var nav = document.getElementById("main-nav");
        if (toggle && nav) {
            toggle.addEventListener("click", function () {
                var open = nav.classList.toggle("is-open");
                toggle.setAttribute("aria-expanded", open ? "true" : "false");
            });
        }

        var subToggles = document.querySelectorAll(".submenu-toggle");
        Array.prototype.forEach.call(subToggles, function (btn) {
            btn.addEventListener("click", function () {
                var item = btn.closest(".main-nav__item");
                var open = item.classList.toggle("is-open");
                btn.setAttribute("aria-expanded", open ? "true" : "false");
            });
        });

        document.addEventListener("keydown", function (event) {
            if (event.key !== "Escape") { return; }
            Array.prototype.forEach.call(document.querySelectorAll(".main-nav__item.is-open"), function (item) {
                item.classList.remove("is-open");
                var btn = item.querySelector(".submenu-toggle");
                if (btn) { btn.setAttribute("aria-expanded", "false"); btn.focus(); }
            });
        });
    });
})();
