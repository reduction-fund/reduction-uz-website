// reduction.uz — интерактивная карта регионов на странице «Региональные представители».
// Нажатие на регион (или выбор в списке) показывает карточку представителя: на широком экране —
// в свободном углу карты, на узком — под картой.
// Без JavaScript регион — обычная ссылка на карточку в списке ниже.
(function () {
    "use strict";

    function ready(fn) {
        if (document.readyState !== "loading") { fn(); } else { document.addEventListener("DOMContentLoaded", fn); }
    }

    function each(list, fn) { Array.prototype.forEach.call(list, fn); }

    function init(root) {
        var svg = root.querySelector("[data-region-svg]");
        var panel = root.querySelector("[data-region-panel]");
        var title = root.querySelector("[data-region-title]");
        var body = root.querySelector("[data-region-body]");
        var closeBtn = root.querySelector("[data-region-close]");
        var select = root.querySelector("[data-region-select]");
        var picker = root.querySelector("[data-region-picker]");
        var outline = root.querySelector("[data-region-outline]");
        var focusRing = root.querySelector("[data-region-focus]");
        if (!svg || !panel || !body) { return; }

        var links = {};
        each(svg.querySelectorAll("a.region[data-region]"), function (link) { links[link.getAttribute("data-region")] = link; });
        var labels = {};
        each(svg.querySelectorAll("[data-label]"), function (label) { labels[label.getAttribute("data-label")] = label; });

        var current = null;
        var reduceMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

        root.classList.add("is-ready");
        if (picker) { picker.hidden = false; }

        function cardsFor(code) {
            return document.querySelectorAll('.people .person-card[data-region="' + code + '"]');
        }

        function reveal() {
            var behavior = reduceMotion ? "auto" : "smooth";
            try {
                panel.scrollIntoView({ block: "nearest", behavior: behavior });
            } catch (e) {
                panel.scrollIntoView(false);
            }
        }

        function setActive(code, on) {
            if (!code) { return; }
            if (links[code]) { links[code].classList.toggle("is-active", on); }
            if (labels[code]) { labels[code].classList.toggle("is-active", on); }
        }

        function show(code, options) {
            options = options || {};
            var link = links[code];
            var cards = cardsFor(code);
            if (!link || !cards.length) { return; }
            setActive(current, false);
            current = code;
            setActive(code, true);
            if (outline) { outline.setAttribute("href", "#region-shape-" + code); }
            title.textContent = link.getAttribute("aria-label") || "";
            body.textContent = "";
            each(cards, function (card) {
                var copy = card.cloneNode(true);
                copy.removeAttribute("id");
                // Копия без эффектов появления и «прожектора» из motion.js — они привязаны к оригиналу
                copy.classList.remove("reveal", "is-revealed", "spot");
                copy.style.removeProperty("--reveal-delay");
                copy.classList.add("person-card--compact");
                body.appendChild(copy);
            });
            panel.hidden = false;
            root.classList.add("has-selection");
            if (select) { select.value = code; }
            if (options.hash !== false && window.history && history.replaceState) {
                history.replaceState(null, "", "#" + code);
            }
            if (options.reveal !== false) { reveal(); }
        }

        function close(restoreFocus) {
            if (!current) { return; }
            var link = links[current];
            setActive(current, false);
            current = null;
            panel.hidden = true;
            root.classList.remove("has-selection");
            if (outline) { outline.removeAttribute("href"); }
            if (select) { select.value = ""; }
            if (window.history && history.replaceState && location.hash) {
                history.replaceState(null, "", location.pathname + location.search);
            }
            if (restoreFocus && link) { link.focus(); }
        }

        svg.addEventListener("click", function (event) {
            var link = event.target.closest ? event.target.closest("a.region") : null;
            if (link) {
                event.preventDefault();
                var code = link.getAttribute("data-region");
                if (code === current) { close(false); } else { show(code); }
            } else {
                close(false);
            }
        });

        // Рамка фокуса поверх соседних регионов (у самого контура её частично закрывают соседи)
        if (focusRing) {
            svg.addEventListener("focusin", function (event) {
                var link = event.target.closest ? event.target.closest("a.region") : null;
                var visible = true;
                try { visible = link && link.matches(":focus-visible"); } catch (e) { /* старый браузер */ }
                if (link && visible) {
                    focusRing.setAttribute("href", "#region-shape-" + link.getAttribute("data-region"));
                }
            });
            svg.addEventListener("focusout", function () { focusRing.removeAttribute("href"); });
        }

        if (select) {
            select.addEventListener("change", function () {
                if (select.value) { show(select.value); } else { close(false); }
            });
        }

        if (closeBtn) { closeBtn.addEventListener("click", function () { close(true); }); }

        root.addEventListener("keydown", function (event) {
            if (event.key === "Escape" && current) {
                event.preventDefault();
                close(true);
            }
        });

        // Ссылка вида …/regional-representatives/#andijan сразу открывает регион
        var initial = (location.hash || "").slice(1);
        if (initial && links[initial]) { show(initial, { hash: false, reveal: false }); }
    }

    ready(function () {
        each(document.querySelectorAll("[data-region-map]"), init);
    });
})();
