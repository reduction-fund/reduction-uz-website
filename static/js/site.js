// reduction.uz — мобильное меню, подменю, переключатель темы. Анимации — в motion.js.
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
        if (nav) {
            // Номер пункта — для каскадного появления пунктов в мобильном меню (motion.css)
            Array.prototype.forEach.call(nav.querySelectorAll(".main-nav__item"), function (item, index) {
                item.style.setProperty("--i", String(Math.min(index, 10)));
            });
        }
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
            var running = null;
            themeButton.addEventListener("click", function () {
                var root = document.documentElement;
                var next = currentTheme() === "dark" ? "light" : "dark";
                var apply = function () {
                    root.setAttribute("data-theme", next);
                    try { window.localStorage.setItem("theme", next); } catch (e) { /* без сохранения */ }
                    sync();
                };
                var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
                if (!document.startViewTransition || reduce) { apply(); return; }

                // Новая тема раскрывается кругом от кнопки. Повторное нажатие прерывает
                // текущий переход и сразу начинает новый.
                var rect = themeButton.getBoundingClientRect();
                var x = rect.left + rect.width / 2;
                var y = rect.top + rect.height / 2;
                var radius = Math.hypot(Math.max(x, window.innerWidth - x), Math.max(y, window.innerHeight - y));
                root.classList.add("theme-vt");
                var transition = document.startViewTransition(apply);
                running = transition;
                transition.ready.then(function () {
                    root.animate(
                        { clipPath: ["circle(0px at " + x + "px " + y + "px)", "circle(" + radius + "px at " + x + "px " + y + "px)"] },
                        { duration: 600, easing: "cubic-bezier(.65, 0, .35, 1)", pseudoElement: "::view-transition-new(root)" }
                    );
                }).catch(function () { /* переход пропущен */ });
                transition.finished.then(done, done);
                function done() {
                    if (running === transition) { running = null; root.classList.remove("theme-vt"); }
                }
            });
            if (window.matchMedia) {
                var media = window.matchMedia("(prefers-color-scheme: dark)");
                if (media.addEventListener) { media.addEventListener("change", sync); }
            }
        }
    });
})();
