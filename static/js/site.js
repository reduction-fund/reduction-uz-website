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
        var setNavOpen = function (open) {
            if (!toggle || !nav) { return; }
            nav.classList.toggle("is-open", open);
            toggle.setAttribute("aria-expanded", open ? "true" : "false");
            document.body.classList.toggle("nav-open", open);
        };
        if (toggle && nav) {
            toggle.addEventListener("click", function () { setNavOpen(!nav.classList.contains("is-open")); });
        }

        Array.prototype.forEach.call(document.querySelectorAll(".submenu-toggle"), function (btn) {
            btn.addEventListener("click", function () {
                var item = btn.closest(".main-nav__item");
                closeSubmenus(item);
                var open = item.classList.toggle("is-open");
                btn.setAttribute("aria-expanded", open ? "true" : "false");
            });
        });

        // Выбор языка: мышью список всплывает при наведении (CSS), по нажатию — открывается и закрывается здесь
        var langMenu = document.querySelector("[data-lang-menu]");
        var langToggle = langMenu && langMenu.querySelector(".lang-menu__toggle");
        var setLangOpen = function (open, focusToggle) {
            if (!langToggle) { return; }
            langMenu.classList.toggle("is-open", open);
            langToggle.setAttribute("aria-expanded", open ? "true" : "false");
            if (focusToggle) { langToggle.focus(); }
        };
        if (langToggle) {
            langToggle.addEventListener("click", function (event) {
                var open = !langMenu.classList.contains("is-open");
                setLangOpen(open, false);
                // detail === 0 — кнопку нажали с клавиатуры: переводим фокус в список
                if (open && event.detail === 0) {
                    var current = langMenu.querySelector(".lang-switcher a.is-active") || langMenu.querySelector(".lang-switcher a");
                    if (current) { current.focus(); }
                }
            });
            langMenu.addEventListener("focusout", function (event) {
                if (!langMenu.contains(event.relatedTarget)) { setLangOpen(false, false); }
            });
            langMenu.addEventListener("keydown", function (event) {
                if (event.key !== "ArrowDown" && event.key !== "ArrowUp") { return; }
                var links = Array.prototype.slice.call(langMenu.querySelectorAll(".lang-switcher a"));
                var index = links.indexOf(document.activeElement);
                if (!langMenu.classList.contains("is-open")) { setLangOpen(true, false); }
                event.preventDefault();
                var next = index < 0 ? (event.key === "ArrowDown" ? 0 : links.length - 1)
                    : (index + (event.key === "ArrowDown" ? 1 : -1) + links.length) % links.length;
                links[next].focus();
            });
        }

        document.addEventListener("click", function (event) {
            if (!event.target.closest(".main-nav__item")) { closeSubmenus(null); }
            if (langMenu && !langMenu.contains(event.target)) { setLangOpen(false, false); }
        });

        document.addEventListener("keydown", function (event) {
            if (event.key !== "Escape") { return; }
            if (langMenu && langMenu.classList.contains("is-open")) {
                setLangOpen(false, langMenu.contains(document.activeElement));
                return;
            }
            var open = document.querySelector(".main-nav__item.is-open");
            if (open) {
                closeSubmenus(null);
                var btn = open.querySelector(".submenu-toggle");
                if (btn) { btn.focus(); }
                return;
            }
            if (nav && nav.classList.contains("is-open")) {
                setNavOpen(false);
                toggle.focus();
            }
        });

        // Safari и Firefox по кнопке «Назад» показывают страницу такой, какой её оставили.
        // Уходя, закрываем меню и список языков, чтобы посетитель не вернулся к открытым.
        window.addEventListener("pagehide", function () {
            setNavOpen(false);
            closeSubmenus(null);
            setLangOpen(false, false);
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
            // Тему могли сменить на другой странице или в другой вкладке
            var adopt = function () {
                try {
                    var saved = window.localStorage.getItem("theme");
                    if (saved === "dark" || saved === "light") { document.documentElement.setAttribute("data-theme", saved); }
                } catch (e) { /* localStorage недоступен */ }
                sync();
            };
            window.addEventListener("pageshow", function (event) { if (event.persisted) { adopt(); } });
            window.addEventListener("storage", function (event) { if (event.key === "theme") { adopt(); } });
        }
    });
    // ---------- Таблицы шире экрана: подсказка, что их можно прокрутить ----------
    ready(function () {
        var wraps = document.querySelectorAll(".table-wrap");
        if (!wraps.length) { return; }
        function update(wrap) {
            var scrollable = wrap.scrollWidth > wrap.clientWidth + 1;
            wrap.classList.toggle("is-scrollable", scrollable);
            wrap.classList.toggle("is-end", !scrollable || wrap.scrollLeft + wrap.clientWidth >= wrap.scrollWidth - 2);
        }
        Array.prototype.forEach.call(wraps, function (wrap) {
            update(wrap);
            wrap.addEventListener("scroll", function () { update(wrap); }, { passive: true });
        });
        if (window.ResizeObserver) {
            var observer = new ResizeObserver(function (entries) {
                entries.forEach(function (entry) { update(entry.target); });
            });
            Array.prototype.forEach.call(wraps, function (wrap) { observer.observe(wrap); });
        }
    });
    // ---------- Видеоблог: превью при наведении, формат плеера, одно видео за раз ----------
    ready(function () {
        var canHover = window.matchMedia && window.matchMedia("(hover: hover) and (pointer: fine)").matches;
        var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
        if (canHover && !reduce) {
            Array.prototype.forEach.call(document.querySelectorAll("[data-video-preview]"), function (card) {
                var video = card.querySelector(".video-card__preview");
                if (!video) { return; }
                var timer = null;
                card.addEventListener("mouseenter", function () {
                    // Небольшая задержка: курсор, проходящий мимо, не запускает загрузку видео
                    timer = window.setTimeout(function () {
                        if (video.dataset.src && !video.getAttribute("src")) {
                            video.setAttribute("src", video.dataset.src);
                        }
                        var playing = video.play();
                        card.classList.add("is-previewing");
                        if (playing && playing.catch) { playing.catch(function () { card.classList.remove("is-previewing"); }); }
                    }, 180);
                });
                card.addEventListener("mouseleave", function () {
                    window.clearTimeout(timer);
                    card.classList.remove("is-previewing");
                    if (!video.paused) { video.pause(); }
                });
            });
        }
        var players = document.querySelectorAll("[data-video-player]");
        Array.prototype.forEach.call(players, function (player) {
            // Формат берём из самого файла: если редактор ошибся, плеер всё равно примет нужную форму
            player.addEventListener("loadedmetadata", function () {
                var post = player.closest(".vpost");
                if (post && player.videoWidth && player.videoHeight) {
                    post.classList.toggle("vpost--vertical", player.videoHeight > player.videoWidth);
                }
            });
            player.addEventListener("play", function () {
                Array.prototype.forEach.call(players, function (other) {
                    if (other !== player && !other.paused) { other.pause(); }
                });
            });
        });
    });
})();
