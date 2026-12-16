// reduction.uz — минимальный JavaScript: мобильное меню, подменю, переключатель темы.
// Сайт полностью работает и без JavaScript.
(function () {
    "use strict";

    function ready(fn) {
        if (document.readyState !== "loading") { fn(); } else { document.addEventListener("DOMContentLoaded", fn); }
    }

    function closeSubmenus(except) {
        Array.prototype.forEach.call(document.querySelectorAll(".main-nav__item.is-open"), function (item) {
            if (item === except) { return; }
            item.classList.remove("is-open");
            var btn = item.querySelector(".submenu-toggle");
            if (btn) { btn.setAttribute("aria-expanded", "false"); }
        });
    }

    function currentTheme() {
        var explicit = document.documentElement.getAttribute("data-theme");
        if (explicit) { return explicit; }
        return window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
    }

    ready(function () {
        var toggle = document.querySelector(".nav-toggle");
        var nav = document.getElementById("main-nav");
        if (toggle && nav) {
            toggle.addEventListener("click", function () {
                var open = nav.classList.toggle("is-open");
                toggle.setAttribute("aria-expanded", open ? "true" : "false");
                document.body.classList.toggle("nav-open", open);
            });
        }

        Array.prototype.forEach.call(document.querySelectorAll(".submenu-toggle"), function (btn) {
            btn.addEventListener("click", function () {
                var item = btn.closest(".main-nav__item");
                closeSubmenus(item);
                var open = item.classList.toggle("is-open");
                btn.setAttribute("aria-expanded", open ? "true" : "false");
            });
        });

        document.addEventListener("click", function (event) {
            if (!event.target.closest(".main-nav__item")) { closeSubmenus(null); }
        });

        document.addEventListener("keydown", function (event) {
            if (event.key !== "Escape") { return; }
            var open = document.querySelector(".main-nav__item.is-open");
            if (open) {
                closeSubmenus(null);
                var btn = open.querySelector(".submenu-toggle");
                if (btn) { btn.focus(); }
            }
        });

        var themeButton = document.querySelector(".theme-toggle");
        if (themeButton) {
            var sync = function () {
                themeButton.setAttribute("aria-pressed", currentTheme() === "dark" ? "true" : "false");
            };
            sync();
            themeButton.hidden = false;
            themeButton.addEventListener("click", function () {
                var next = currentTheme() === "dark" ? "light" : "dark";
                document.documentElement.setAttribute("data-theme", next);
                try { window.localStorage.setItem("theme", next); } catch (e) { /* без сохранения */ }
                sync();
            });
            if (window.matchMedia) {
                var media = window.matchMedia("(prefers-color-scheme: dark)");
                if (media.addEventListener) { media.addEventListener("change", sync); }
            }
        }
    });
})();
