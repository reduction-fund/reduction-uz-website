// reduction.uz — анимации и микровзаимодействия.
// Всё здесь — постепенное улучшение: без этого файла сайт работает полностью.
// Учитывается настройка «Уменьшить движение» (prefers-reduced-motion): тогда остаются только
// мгновенные изменения состояния. Стили — в css/motion.css. Без сторонних библиотек.
(function () {
    "use strict";

    var reduceQuery = window.matchMedia("(prefers-reduced-motion: reduce)");
    var finePointer = window.matchMedia("(hover: hover) and (pointer: fine)");
    var EASE_OUT = "cubic-bezier(.22, 1, .36, 1)";

    function reduced() { return reduceQuery.matches; }
    function each(selector, fn, scope) { Array.prototype.forEach.call((scope || document).querySelectorAll(selector), fn); }
    function clamp(value, min, max) { return Math.max(min, Math.min(max, value)); }
    function ready(fn) {
        function run() {
            if (document.readyState !== "loading") { fn(); } else { document.addEventListener("DOMContentLoaded", fn); }
        }
        // Страница, подготовленная заранее (предзагрузка по наведению), оживает, когда её открыли.
        if (document.prerendering) {
            document.addEventListener("prerenderingchange", run, { once: true });
        } else {
            run();
        }
    }

    // Положение элемента внутри контейнера без учёта transform / scale (их меняют анимации).
    function offsetWithin(el, host) {
        var x = 0, y = 0, node = el;
        while (node && node !== host) {
            x += node.offsetLeft;
            y += node.offsetTop;
            node = node.offsetParent;
        }
        return node === host ? { x: x, y: y, w: el.offsetWidth, h: el.offsetHeight } : null;
    }

    // ---------------------------------------------------------------- индикатор вкладок
    // Подсветка «перетекает» от пункта к пункту: отдельно под курсором (hover) и у текущего пункта.
    // Переходы на CSS, поэтому любое движение можно прервать — индикатор поедет к новой цели
    // из того места, где находится сейчас.

    function TabIndicator(host, itemSelector, isActive, options) {
        this.host = host;
        this.itemSelector = itemSelector;
        this.isActive = isActive;
        this.sticky = (options && options.sticky) || null;
        this.hover = document.createElement("span");
        this.active = document.createElement("span");
        this.hover.className = "ti__hover";
        this.active.className = "ti__active";
        this.hover.setAttribute("aria-hidden", "true");
        this.active.setAttribute("aria-hidden", "true");
        if (window.getComputedStyle(host).position === "static") { host.classList.add("ti-pos"); }
        host.classList.add("ti-host", "ti-instant");
        host.insertBefore(this.active, host.firstChild);
        host.insertBefore(this.hover, host.firstChild);
        this.marks = this.readMarks();
        this.placeActive();
        var self = this;
        requestAnimationFrame(function () { requestAnimationFrame(function () { host.classList.remove("ti-instant"); }); });

        host.addEventListener("pointerover", function (event) {
            if (event.pointerType === "touch") { return; }
            var item = self.itemFrom(event.target);
            if (item) { self.moveHover(item); }
        });
        host.addEventListener("pointerleave", function () { self.leave(); });
        host.addEventListener("focusin", function (event) {
            var item = self.itemFrom(event.target);
            if (item && event.target.matches(":focus-visible")) { self.moveHover(item); }
        });
        host.addEventListener("focusout", function (event) {
            if (!host.contains(event.relatedTarget)) { self.leave(); }
        });
        host.addEventListener("click", function (event) {
            var link = event.target.closest("a[href]");
            var item = self.itemFrom(event.target);
            if (link && item && !event.defaultPrevented && event.button === 0 && !(event.metaKey || event.ctrlKey || event.shiftKey)) {
                self.select(item, link);
            } else if (self.sticky) {
                // Подменю открыли или закрыли кнопкой — подсветка остаётся у открытого пункта.
                requestAnimationFrame(function () { self.leave(true); });
            }
        });
        if (window.ResizeObserver) {
            new ResizeObserver(function () {
                host.classList.add("ti-instant");
                self.placeActive();
                self.hover.classList.remove("is-shown");
                requestAnimationFrame(function () { host.classList.remove("ti-instant"); });
            }).observe(host);
        }
        // Safari и Firefox по кнопке «Назад» показывают страницу такой, какой её оставили:
        // возвращаем отметку текущего пункта, которую select() перенёс на нажатую ссылку.
        window.addEventListener("pagehide", function () { self.reset(); });
    }

    // Какие пункты отмечены текущими: [элемент, значение aria-current, есть ли is-active]
    TabIndicator.prototype.readMarks = function () {
        return Array.prototype.map.call(this.host.querySelectorAll("[aria-current], .is-active"), function (el) {
            return [el, el.getAttribute("aria-current"), el.classList.contains("is-active")];
        });
    };

    TabIndicator.prototype.clearMarks = function () {
        this.readMarks().forEach(function (mark) {
            mark[0].removeAttribute("aria-current");
            mark[0].classList.remove("is-active");
        });
    };

    TabIndicator.prototype.reset = function () {
        this.clearMarks();
        this.marks.forEach(function (mark) {
            if (mark[1] !== null) { mark[0].setAttribute("aria-current", mark[1]); }
            mark[0].classList.toggle("is-active", mark[2]);
        });
        var host = this.host;
        host.classList.add("ti-instant");
        this.hover.classList.remove("is-shown");
        this.placeActive();
        requestAnimationFrame(function () { requestAnimationFrame(function () { host.classList.remove("ti-instant"); }); });
    };

    TabIndicator.prototype.itemFrom = function (target) {
        var item = target && target.closest ? target.closest(this.itemSelector) : null;
        return item && this.host.contains(item) ? item : null;
    };

    TabIndicator.prototype.items = function () {
        return Array.prototype.slice.call(this.host.querySelectorAll(this.itemSelector));
    };

    TabIndicator.prototype.position = function (indicator, item) {
        var box = offsetWithin(item, this.host);
        if (!box) { return false; }
        indicator.style.translate = box.x + "px " + box.y + "px";
        indicator.style.width = box.w + "px";
        indicator.style.height = box.h + "px";
        return true;
    };

    TabIndicator.prototype.placeActive = function () {
        var current = null;
        var self = this;
        this.items().forEach(function (item) { if (!current && self.isActive(item)) { current = item; } });
        if (current && this.position(this.active, current)) {
            this.active.classList.add("is-shown");
        } else {
            this.active.classList.remove("is-shown");
        }
    };

    TabIndicator.prototype.moveHover = function (item) {
        var hover = this.hover;
        if (!hover.classList.contains("is-shown")) {
            // Подсветка появляется на месте, а не прилетает издалека.
            hover.classList.add("ti-jump");
            this.position(hover, item);
            void hover.offsetWidth;
            hover.classList.remove("ti-jump");
            hover.classList.add("is-shown");
        } else {
            this.position(hover, item);
        }
    };

    TabIndicator.prototype.leave = function (keepSticky) {
        var stickyItem = this.sticky ? this.host.querySelector(this.sticky) : null;
        if (stickyItem) {
            this.moveHover(stickyItem);
        } else if (!keepSticky || !this.host.matches(":hover")) {
            this.hover.classList.remove("is-shown");
        }
    };

    // Нажали на пункт: текущий индикатор сразу едет к нему, пока загружается страница.
    TabIndicator.prototype.select = function (item, link) {
        if (link.target && link.target !== "_self") { return; }
        this.clearMarks();
        if (link.closest(".lang-switcher")) { link.classList.add("is-active"); } else { link.setAttribute("aria-current", "page"); }
        if (item.classList.contains("main-nav__item")) { item.classList.add("is-active"); }
        if (this.position(this.active, item)) { this.active.classList.add("is-shown"); }
    };

    function setupIndicators() {
        var lang = document.querySelector(".lang-switcher");
        if (lang) {
            new TabIndicator(lang, "a", function (a) { return a.classList.contains("is-active"); });
        }
        each(".filter-chips", function (host) {
            new TabIndicator(host, "a", function (a) { return a.hasAttribute("aria-current"); });
        });
        each(".section-menu__full", function (host) {
            new TabIndicator(host, "li > a", function (a) { return a.hasAttribute("aria-current"); });
        });
        var navList = document.querySelector(".main-nav__list");
        if (navList && navList.parentElement) {
            new TabIndicator(navList.parentElement, ".main-nav__item", function (li) { return li.classList.contains("is-active"); },
                { sticky: ".main-nav__item.is-open" });
        }
    }

    // ---------------------------------------------------------------- направление перехода
    // Запоминаем, куда идёт посетитель: дальше по списку вкладок, страниц или языков — «вперёд»,
    // обратно — «назад». На новой странице theme-init.js передаёт это в View Transition.

    function linkIndex(links, link) { return Array.prototype.indexOf.call(links, link); }

    function directionFor(link) {
        var pagination = link.closest(".pagination");
        if (pagination) {
            if (link.rel === "next") { return "forward"; }
            if (link.rel === "prev") { return "backward"; }
            var shown = pagination.querySelector("[aria-current]");
            var from = shown ? parseInt(shown.textContent, 10) : 0;
            var to = parseInt(link.textContent, 10);
            return isNaN(to) || to === from ? null : (to > from ? "forward" : "backward");
        }
        var group = link.closest(".filter-chips, .lang-switcher, .section-menu__full, .section-menu__compact, .main-nav");
        if (!group) { return null; }
        var links = group.querySelectorAll("a[href]");
        var current = group.querySelector('a[aria-current="page"]') || group.querySelector("a[aria-current], a.is-active");
        var target = linkIndex(links, link);
        var origin = current ? linkIndex(links, current) : -1;
        if (target === origin) { return null; }
        return target > origin ? "forward" : "backward";
    }

    function setupDirections() {
        // В фазе захвата: индикатор вкладок сразу после этого переставит aria-current.
        document.addEventListener("click", function (event) {
            if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) { return; }
            var link = event.target.closest ? event.target.closest("a[href]") : null;
            if (!link || (link.target && link.target !== "_self") || link.origin !== window.location.origin) { return; }
            var direction = directionFor(link);
            try {
                if (direction) {
                    window.sessionStorage.setItem("vt-direction", JSON.stringify({ url: link.href, direction: direction, time: Date.now() }));
                } else {
                    window.sessionStorage.removeItem("vt-direction");
                }
            } catch (e) { /* sessionStorage недоступен */ }
        }, true);
    }

    // ---------------------------------------------------------------- прожектор и «магнит»

    var SPOT = ".quick-tile, .link-card__link, .news-card, .stats__item, .tender-row, .event-row, .person-card, " +
        ".bot-card, .file-link, .contact-card, .doc-details";
    var SPOT_DARK = ".anticor__inner, .cta";

    function setupPointerEffects() {
        if (!finePointer.matches) { return; }
        each(SPOT, function (el) { el.classList.add("spot"); });
        each(SPOT_DARK, function (el) { el.classList.add("spot-dark"); });
        var hero = document.querySelector(".hero");
        var magnets = Array.prototype.slice.call(document.querySelectorAll(".button, .back-to-top"));
        var lastEvent = null;
        var frame = null;

        function resetMagnet(el) {
            if (!el.classList.contains("is-magnet")) { return; }
            el.classList.remove("is-magnet");
            el.style.setProperty("--mag-x", "0px");
            el.style.setProperty("--mag-y", "0px");
            el._mag = null;
        }

        function update() {
            frame = null;
            var event = lastEvent;
            var target = event.target && event.target.closest ? event.target : null;
            var lit = target ? target.closest(".spot, .spot-dark, .hero") : null;
            if (lit) {
                var rect = lit.getBoundingClientRect();
                lit.style.setProperty("--sx", (event.clientX - rect.left) + "px");
                lit.style.setProperty("--sy", (event.clientY - rect.top) + "px");
            }
            if (hero) { hero.classList.toggle("is-lit", lit === hero); }
            if (reduced()) { return; }

            // «Магнит»: кнопка тянется к курсору, когда он рядом, и пружинит обратно.
            magnets.forEach(function (el) {
                var rect = el.getBoundingClientRect();
                if (!rect.width) { resetMagnet(el); return; }
                var offset = el._mag || { x: 0, y: 0 };
                var cx = rect.left + rect.width / 2 - offset.x;
                var cy = rect.top + rect.height / 2 - offset.y;
                var dx = event.clientX - cx;
                var dy = event.clientY - cy;
                if (Math.abs(dx) < rect.width / 2 + 28 && Math.abs(dy) < rect.height / 2 + 24) {
                    var mx = clamp(dx * 0.3, -12, 12);
                    var my = clamp(dy * 0.4, -9, 9);
                    el._mag = { x: mx, y: my };
                    el.classList.add("is-magnet");
                    el.style.setProperty("--mag-x", mx.toFixed(1) + "px");
                    el.style.setProperty("--mag-y", my.toFixed(1) + "px");
                } else {
                    resetMagnet(el);
                }
            });
        }

        document.addEventListener("pointermove", function (event) {
            if (event.pointerType !== "mouse" && event.pointerType !== "pen") { return; }
            lastEvent = event;
            if (!frame) { frame = requestAnimationFrame(update); }
        }, { passive: true });
        document.documentElement.addEventListener("mouseleave", function () {
            if (hero) { hero.classList.remove("is-lit"); }
            magnets.forEach(resetMagnet);
        });
    }

    // ---------------------------------------------------------------- счётчики
    // «12 500», «98 %», «1,5 млн» — число плавно набирается при появлении на экране.
    // Формат (разделитель тысяч, десятичная запятая, приставки) сохраняется.

    function parseFigure(text) {
        var match = text.match(/\d(?:[\d\u00a0\u202f ,.]*\d)?/);
        if (!match) { return null; }
        var token = match[0];
        var decimalSep = "";
        var decimals = 0;
        var lastSep = Math.max(token.lastIndexOf(","), token.lastIndexOf("."));
        if (lastSep > -1 && token.length - lastSep - 1 !== 3) {
            decimalSep = token.charAt(lastSep);
            decimals = token.length - lastSep - 1;
        }
        var integerPart = decimalSep ? token.slice(0, lastSep) : token;
        var groupMatch = integerPart.match(/\d([^\d])\d{3}/);
        var groupSep = groupMatch ? groupMatch[1] : "";
        var value = parseFloat(integerPart.replace(/[^\d]/g, "") + (decimals ? "." + token.slice(lastSep + 1) : ""));
        if (isNaN(value) || value === 0) { return null; }
        return {
            prefix: text.slice(0, match.index),
            suffix: text.slice(match.index + token.length),
            value: value,
            format: function (n) {
                var fixed = n.toFixed(decimals);
                var parts = fixed.split(".");
                var whole = parts[0];
                if (groupSep) { whole = whole.replace(/\B(?=(\d{3})+(?!\d))/g, groupSep); }
                return whole + (decimals ? decimalSep + parts[1] : "");
            }
        };
    }

    function setupCounters() {
        if (reduced() || !("IntersectionObserver" in window)) { return; }
        var observer = new IntersectionObserver(function (entries) {
            entries.forEach(function (entry) {
                if (!entry.isIntersecting) { return; }
                observer.unobserve(entry.target);
                var el = entry.target;
                var figure = el._figure;
                var visual = el.querySelector(".stats__visual");
                var start = performance.now();
                var duration = 1500 + Math.min(700, String(Math.round(figure.value)).length * 90);
                (function tick(now) {
                    var t = Math.min(1, (now - start) / duration);
                    var eased = 1 - Math.pow(1 - t, 4);
                    visual.textContent = figure.prefix + figure.format(figure.value * eased) + figure.suffix;
                    if (t < 1) { requestAnimationFrame(tick); }
                })(start);
            });
        }, { threshold: 0.6 });
        each(".stats__value", function (el) {
            var text = el.textContent.trim();
            var figure = parseFigure(text);
            if (!figure) { return; }
            el._figure = figure;
            // Программы чтения с экрана сразу получают итоговое значение, анимация — только визуальная.
            el.textContent = "";
            var spoken = document.createElement("span");
            spoken.className = "visually-hidden";
            spoken.textContent = text;
            var visual = document.createElement("span");
            visual.className = "stats__visual";
            visual.setAttribute("aria-hidden", "true");
            visual.textContent = figure.prefix + figure.format(0) + figure.suffix;
            el.appendChild(spoken);
            el.appendChild(visual);
            observer.observe(el);
        });
        // Напечатать страницу могут, не долистав до счётчиков: на бумаге нужны итоговые числа, а не нули
        window.addEventListener("beforeprint", function () {
            each(".stats__visual", function (visual) { visual.textContent = visual.previousElementSibling.textContent; });
        });
    }

    // ---------------------------------------------------------------- раскрывающиеся карточки
    // <details> (вопросы-ответы, биографии) раскрываются по высоте. Повторное нажатие во время
    // анимации разворачивает её с текущей высоты, без рывка.

    function smoothDetails(details) {
        var summary = details.querySelector(":scope > summary");
        if (!summary) { return; }
        var animation = null;
        summary.addEventListener("click", function (event) {
            if (reduced() || !details.animate) { return; }
            event.preventDefault();
            var opening = !details.open || details.classList.contains("is-closing");
            var from = details.offsetHeight;
            if (animation) { animation.cancel(); animation = null; }
            var border = details.offsetHeight - details.clientHeight;
            details.style.overflow = "hidden";
            var to;
            if (opening) {
                details.classList.remove("is-closing");
                details.open = true;
                to = details.offsetHeight;
            } else {
                details.classList.add("is-closing");
                to = summary.offsetHeight + border;
            }
            var current = animation = details.animate(
                { height: [from + "px", to + "px"] },
                { duration: clamp(180 + Math.abs(to - from) * 0.5, 220, 520), easing: EASE_OUT }
            );
            current.onfinish = function () {
                if (animation !== current) { return; }
                animation = null;
                if (!opening) {
                    details.open = false;
                    details.classList.remove("is-closing");
                }
                details.style.overflow = "";
            };
        });
    }

    // ---------------------------------------------------------------- «Наверх»

    function setupBackToTop() {
        var button = document.querySelector(".back-to-top");
        if (!button) { return; }
        button.hidden = false;
        var shown = false;
        var ticking = false;
        function update() {
            ticking = false;
            var show = window.scrollY > Math.max(640, window.innerHeight * 0.9);
            if (show === shown) { return; }
            shown = show;
            button.classList.toggle("is-visible", show);
            if (!show && document.activeElement === button) {
                var brand = document.querySelector(".brand");
                if (brand) { brand.focus({ preventScroll: true }); }
            }
        }
        window.addEventListener("scroll", function () {
            if (!ticking) { ticking = true; requestAnimationFrame(update); }
        }, { passive: true });
        update();
        button.addEventListener("click", function () {
            window.scrollTo({ top: 0, behavior: reduced() ? "auto" : "smooth" });
            var brand = document.querySelector(".brand");
            if (brand) { brand.focus({ preventScroll: true }); }
        });
    }

    // ---------------------------------------------------------------- появление при прокрутке

    var REVEAL = ".section__head, .news-card, .link-card, .stats__item, .tender-row, .event-row, .doc-list, " +
        ".person-card, .bot-card, .cta, .anticor__inner, .accordion-item, .empty-state, .contact-card, " +
        ".block-quote, .notice, .file-list, .doc-details, .table-wrap";

    function setupReveal() {
        if (reduced() || !("IntersectionObserver" in window)) { return; }
        var viewport = window.innerHeight;
        var observer = new IntersectionObserver(function (entries) {
            var visible = entries.filter(function (entry) { return entry.isIntersecting; })
                .map(function (entry) { return entry.target; })
                .sort(function (a, b) { return a.getBoundingClientRect().top - b.getBoundingClientRect().top; });
            visible.forEach(function (el, index) {
                observer.unobserve(el);
                el.style.setProperty("--reveal-delay", Math.min(index, 6) * 70 + "ms");
                el.classList.add("is-revealed");
                // После появления возвращаем элементу его обычные переходы (наведение и т. п.).
                window.setTimeout(function () {
                    el.classList.remove("reveal", "is-revealed");
                    el.style.removeProperty("--reveal-delay");
                }, 1300 + Math.min(index, 6) * 70);
            });
        }, { rootMargin: "0px 0px -6% 0px", threshold: 0.06 });
        each(REVEAL, function (el) {
            // Только то, что ниже первого экрана: видимое при загрузке не мигает.
            if (el.getBoundingClientRect().top > viewport && !el.closest(".reveal")) {
                el.classList.add("reveal");
                observer.observe(el);
            }
        });
    }

    ready(function () {
        setupIndicators();
        setupDirections();
        setupPointerEffects();
        setupCounters();
        each("details.accordion-item, details.person-card__bio", smoothDetails);
        setupBackToTop();
        setupReveal();
    });
})();
