/* Быстрые ссылки на главной: посетитель меняет порядок плиток (перетаскиванием или кнопками ←/→),
   скрывает лишние, сортирует по алфавиту, возвращает исходный порядок и отменяет любое действие.
   Порядок хранится только в localStorage этого браузера; на сервер ничего не отправляется.
   Перестановки анимируются приёмом FLIP; новая перестановка прерывает предыдущую с текущего места. */
(function () {
    "use strict";

    var root = document.documentElement;
    var section = document.querySelector("[data-quick-tiles]");
    var grid = section && section.querySelector(".quick-grid");
    var tools = section && section.querySelector(".quick-links__tools");
    var template = document.getElementById("quick-tiles-controls");

    function unpend() { root.classList.remove("qt-pending"); }

    var toggle = tools && tools.querySelector('[data-qt-action="edit"]');
    var toast = section && section.querySelector("[data-qt-toast]");

    if (!grid || !toggle || !toast || !template || !("content" in template) || grid.children.length < 2) {
        unpend();
        return;
    }

    var KEY = "quick-tiles:" + root.lang;
    var EASE = "cubic-bezier(.22, 1, .36, 1)";
    var SPRING = "cubic-bezier(.34, 1.56, .64, 1)";
    var UNDO_MS = 6000;
    var LONG_PRESS_MS = 300;
    var motionQuery = window.matchMedia("(prefers-reduced-motion: reduce)");
    var msg = section.dataset;
    var stateOff = toggle.querySelector('[data-qt-state="off"]');
    var stateOn = toggle.querySelector('[data-qt-state="on"]');
    var toastMessage = toast.querySelector("[data-qt-message]");
    var undoButton = toast.querySelector("[data-qt-undo]");
    var progress = toast.querySelector(".toast__progress");
    var live = section.querySelector("[data-qt-live]");
    var items = Array.prototype.slice.call(grid.children);
    var defaults = [];
    var undoStack = [];
    var editing = false;
    var drag = null;
    var progressAnim = null;
    var enterTimer = 0;

    function reduced() { return motionQuery.matches; }
    function keyOf(li) { return li.dataset.qtKey; }
    function isOut(li) { return li.hidden || li.dataset.qtLeaving === "1"; }
    function visibleItems() {
        return Array.prototype.filter.call(grid.children, function (li) { return !isOut(li); });
    }
    function titleOf(li) {
        var title = li.querySelector(".quick-tile__title");
        return (title ? title.textContent : li.textContent).replace(/\s+/g, " ").trim();
    }
    function fmt(text, values) {
        return String(text || "").replace(/\{(\w+)\}/g, function (all, name) {
            return Object.prototype.hasOwnProperty.call(values, name) ? String(values[name]) : all;
        });
    }
    function center(rect) { return { x: rect.left + rect.width / 2, y: rect.top + rect.height / 2 }; }
    function focusQuietly(el) { if (el && el.isConnected) { el.focus({ preventScroll: true }); } }

    /* ---------- Ключи и состояние ---------- */

    var seen = {};
    items.forEach(function (li) {
        var link = li.querySelector("a");
        var key = (link && link.getAttribute("href")) || titleOf(li);
        seen[key] = (seen[key] || 0) + 1;
        li.dataset.qtKey = seen[key] > 1 ? key + "#" + seen[key] : key;
        defaults.push(li.dataset.qtKey);
    });

    function current() {
        var lis = Array.prototype.slice.call(grid.children);
        return { o: lis.map(keyOf), h: lis.filter(isOut).map(keyOf) };
    }
    function same(a, b) {
        return a.o.join("\n") === b.o.join("\n") && a.h.slice().sort().join("\n") === b.h.slice().sort().join("\n");
    }
    function isDefault(state) { return same(state, { o: defaults, h: [] }); }

    /* Сохранённое состояние могло устареть: редактор добавил или убрал плитку. Неизвестные ключи
       отбрасываются, новые плитки встают на своё место по умолчанию; хотя бы одна плитка видна. */
    function normalize(state) {
        var order = [];
        (Array.isArray(state && state.o) ? state.o : []).forEach(function (key) {
            if (defaults.indexOf(key) >= 0 && order.indexOf(key) < 0) { order.push(key); }
        });
        defaults.forEach(function (key, index) {
            if (order.indexOf(key) < 0) { order.splice(Math.min(index, order.length), 0, key); }
        });
        var hidden = (Array.isArray(state && state.h) ? state.h : []).filter(function (key, index, list) {
            return defaults.indexOf(key) >= 0 && list.indexOf(key) === index;
        });
        if (hidden.length >= order.length) { hidden = []; }
        return { o: order, h: hidden };
    }

    function load() {
        try {
            var raw = window.localStorage.getItem(KEY);
            return raw ? normalize(JSON.parse(raw)) : null;
        } catch (error) {
            return null;
        }
    }

    function save() {
        var state = current();
        try {
            if (isDefault(state)) { window.localStorage.removeItem(KEY); }
            else { window.localStorage.setItem(KEY, JSON.stringify(state)); }
        } catch (error) {
            /* Хранилище недоступно (приватный режим): порядок живёт до перезагрузки страницы. */
        }
    }

    function render(state) {
        var byKey = {};
        items.forEach(function (li) {
            byKey[keyOf(li)] = li;
            li.getAnimations().forEach(function (anim) { if (anim.id === "qt-out") { anim.cancel(); } });
        });
        state.o.forEach(function (key) { if (byKey[key]) { grid.appendChild(byKey[key]); } });
        items.forEach(function (li) { li.hidden = state.h.indexOf(keyOf(li)) >= 0; });
        refresh();
    }

    function remember(state) {
        undoStack.push(state || current());
        if (undoStack.length > 30) { undoStack.shift(); }
    }

    /* ---------- FLIP: прерываемая анимация перестановок ---------- */

    function cancelFlip(li) {
        li.getAnimations().forEach(function (anim) { if (anim.id === "qt") { anim.cancel(); } });
    }

    function flip(mutate, skip, options) {
        options = options || {};
        grid.classList.add("qt-settled");
        var active = document.activeElement;
        var keep = active && grid.contains(active) ? active : null;
        var first = new Map();
        /* Снимок берётся до отмены текущих анимаций: так новая анимация стартует с того места,
           где плитка видна сейчас, даже если она ещё летит к прошлой цели. */
        items.forEach(function (li) { if (!isOut(li)) { first.set(li, li.getBoundingClientRect()); } });
        items.forEach(function (li) { if (li !== skip) { cancelFlip(li); } });
        mutate();
        if (keep && document.activeElement !== keep) { focusQuietly(keep); }
        if (reduced()) { return; }
        visibleItems().forEach(function (li, index) {
            if (li === skip) { return; }
            var before = first.get(li);
            var delay = options.stagger ? index * options.stagger : 0;
            var anim;
            if (!before) {
                anim = li.animate(
                    [{ opacity: 0, transform: "scale(.6)" }, { opacity: 1, transform: "none" }],
                    { duration: 460, easing: SPRING, delay: delay, fill: "backwards" }
                );
            } else {
                var a = center(before);
                var b = center(li.getBoundingClientRect());
                var dx = a.x - b.x;
                var dy = a.y - b.y;
                if (Math.abs(dx) < 0.5 && Math.abs(dy) < 0.5) { return; }
                anim = li.animate(
                    [{ transform: "translate(" + dx + "px, " + dy + "px)" }, { transform: "none" }],
                    { duration: 520, easing: EASE, delay: delay, fill: "backwards" }
                );
            }
            anim.id = "qt";
        });
    }

    /* Ставит плитку на позицию index среди видимых плиток. */
    function place(li, index) {
        var others = visibleItems().filter(function (other) { return other !== li; });
        var ref = others[index];
        if (ref) { grid.insertBefore(li, ref); }
        else if (others.length) { grid.insertBefore(li, others[others.length - 1].nextSibling); }
    }

    /* ---------- Кнопки на плитках ---------- */

    var LABELS = { left: msg.msgLeft, right: msg.msgRight, hide: msg.msgHide };
    var proto = template.content.firstElementChild;
    items.forEach(function (li) {
        var controls = proto.cloneNode(true);
        var title = titleOf(li);
        Array.prototype.forEach.call(controls.querySelectorAll(".qt-btn"), function (button, index) {
            var label = LABELS[button.dataset.qt] || "";
            button.setAttribute("aria-label", label + ": " + title);
            button.title = label;
            button.style.setProperty("--i", String(index));
        });
        li.appendChild(controls);
    });

    function setDisabled(button, disabled) {
        if (disabled) { button.setAttribute("aria-disabled", "true"); }
        else { button.removeAttribute("aria-disabled"); }
    }

    function refresh() {
        var visible = visibleItems();
        items.forEach(function (li) {
            var index = visible.indexOf(li);
            li.querySelectorAll(".qt-btn").forEach(function (button) {
                var kind = button.dataset.qt;
                setDisabled(button, index < 0 ||
                    (kind === "left" && index === 0) ||
                    (kind === "right" && index === visible.length - 1) ||
                    (kind === "hide" && visible.length < 2));
            });
        });
    }

    function move(li, step, kind) {
        var visible = visibleItems();
        var from = visible.indexOf(li);
        var to = from + step;
        if (from < 0 || to < 0 || to >= visible.length) { return; }
        remember();
        flip(function () { place(li, to); refresh(); });
        save();
        report(fmt(msg.msgPosition, { title: titleOf(li), position: to + 1, total: visible.length }));
        var button = li.querySelector('[data-qt="' + kind + '"]');
        if (button.getAttribute("aria-disabled") === "true") {
            button = li.querySelector('[data-qt="' + (kind === "left" ? "right" : "left") + '"]');
        }
        focusQuietly(button);
    }

    function hide(li, kind) {
        var visible = visibleItems();
        var index = visible.indexOf(li);
        if (index < 0 || visible.length < 2) { return; }
        remember();
        var neighbour = visible[index + 1] || visible[index - 1];
        li.dataset.qtLeaving = "1";
        refresh();
        focusQuietly(neighbour.querySelector('[data-qt="' + kind + '"]'));

        function finish() {
            delete li.dataset.qtLeaving;
            flip(function () { li.hidden = true; refresh(); });
            save();
        }
        if (reduced()) {
            finish();
        } else {
            cancelFlip(li);
            var out = li.animate(
                [{ opacity: 1, transform: "none" }, { opacity: 0, transform: "scale(.7)" }],
                { duration: 220, easing: "cubic-bezier(.4, 0, 1, 1)", fill: "forwards" }
            );
            out.id = "qt-out";
            out.onfinish = function () { finish(); out.cancel(); };
            out.oncancel = function () { delete li.dataset.qtLeaving; };
        }
        report(fmt(msg.msgHidden, { title: titleOf(li) }));
    }

    function collator() {
        try { return new Intl.Collator([root.lang, "ru", "en"], { sensitivity: "base", numeric: true }); }
        catch (error) { return new Intl.Collator(undefined, { sensitivity: "base", numeric: true }); }
    }

    function arrange(next, text) {
        var state = current();
        if (!same(state, next)) {
            remember(state);
            flip(function () { render(next); }, null, { stagger: 35 });
            save();
        }
        report(text, !same(state, next));
    }

    function sortAZ() {
        var compare = collator();
        var sorted = items.slice().sort(function (a, b) { return compare.compare(titleOf(a), titleOf(b)); });
        arrange({ o: sorted.map(keyOf), h: current().h }, msg.msgSorted);
    }

    function reset() { arrange({ o: defaults.slice(), h: [] }, msg.msgReset); }

    function undo() {
        var state = undoStack.pop();
        if (!state) { return; }
        if (drag) { finishDrag(true); }
        flip(function () { render(state); }, null, { stagger: 20 });
        save();
        report(msg.msgUndone, undoStack.length > 0);
    }

    /* ---------- Сообщение с кнопкой «Отменить» ---------- */

    document.body.appendChild(toast); // вне стека .quick-links, иначе его перекроют соседние блоки

    function announce(text) {
        if (!live) { return; }
        live.textContent = "";
        window.setTimeout(function () { live.textContent = text; }, 80);
    }

    function report(text, undoable) {
        announce(text);
        var focusWasInside = toast.contains(document.activeElement);
        toastMessage.textContent = text;
        undoButton.hidden = undoable === false || !undoStack.length;
        toast.classList.add("is-visible");
        if (!reduced()) {
            toastMessage.animate(
                [{ opacity: 0, transform: "translateY(6px)" }, { opacity: 1, transform: "none" }],
                { duration: 260, easing: EASE }
            );
        }
        if (progressAnim) { progressAnim.cancel(); }
        progressAnim = progress.animate(
            [{ transform: "scaleX(1)" }, { transform: "scaleX(0)" }],
            { duration: UNDO_MS, easing: "linear", fill: "forwards" }
        );
        progressAnim.onfinish = hideToast;
        if (toast.matches(":hover") || toast.contains(document.activeElement)) { progressAnim.pause(); }
        if (focusWasInside && undoButton.hidden) { focusQuietly(editing ? toggle : grid.querySelector(".quick-tile")); }
    }

    function hideToast() {
        if (toast.contains(document.activeElement)) { focusQuietly(editing ? toggle : grid.querySelector(".quick-tile")); }
        toast.classList.remove("is-visible");
        if (progressAnim) { progressAnim.cancel(); progressAnim = null; }
    }

    function pauseToast() { if (progressAnim && progressAnim.playState === "running") { progressAnim.pause(); } }
    function resumeToast() {
        if (progressAnim && progressAnim.playState === "paused" && !toast.matches(":hover") && !toast.contains(document.activeElement)) {
            progressAnim.play();
        }
    }
    toast.addEventListener("pointerenter", pauseToast);
    toast.addEventListener("pointerleave", function () { window.setTimeout(resumeToast, 0); });
    toast.addEventListener("focusin", pauseToast);
    toast.addEventListener("focusout", function () { window.setTimeout(resumeToast, 0); });
    undoButton.addEventListener("click", undo);
    undoButton.setAttribute("aria-keyshortcuts", "Control+Z Meta+Z");

    /* ---------- Режим настройки ---------- */

    function setEditing(on) {
        if (editing === on) { return; }
        editing = on;
        if (!on && drag) { finishDrag(true); }
        section.classList.toggle("qt-editing", on);
        toggle.setAttribute("aria-pressed", String(on));
        stateOff.hidden = on;
        stateOn.hidden = !on;
        items.forEach(function (li) {
            var link = li.querySelector(".quick-tile");
            if (!link) { return; }
            if (on) { link.setAttribute("tabindex", "-1"); }
            else { link.removeAttribute("tabindex"); }
        });
        window.clearTimeout(enterTimer);
        section.classList.toggle("qt-entering", on && !reduced());
        if (on) { enterTimer = window.setTimeout(function () { section.classList.remove("qt-entering"); }, 900); }
    }

    tools.addEventListener("click", function (event) {
        var button = event.target.closest("[data-qt-action]");
        if (!button) { return; }
        var action = button.dataset.qtAction;
        if (action === "edit") { setEditing(!editing); }
        else if (action === "sort") { sortAZ(); }
        else if (action === "reset") { reset(); }
    });

    grid.addEventListener("click", function (event) {
        var button = event.target.closest(".qt-btn");
        if (button) {
            event.preventDefault();
            if (button.getAttribute("aria-disabled") === "true") { return; }
            var li = button.closest("li");
            var kind = button.dataset.qt;
            if (kind === "left") { move(li, -1, kind); }
            else if (kind === "right") { move(li, 1, kind); }
            else if (kind === "hide") { hide(li, kind); }
            return;
        }
        if (editing && event.target.closest(".quick-tile")) { event.preventDefault(); }
    });

    grid.addEventListener("dragstart", function (event) { if (editing) { event.preventDefault(); } });
    grid.addEventListener("contextmenu", function (event) {
        if (editing && event.target.closest(".quick-tile")) { event.preventDefault(); }
    });

    /* ---------- Перетаскивание ---------- */

    function stopMotion(li) {
        cancelFlip(li);
        window.clearTimeout(li.qtDropTimer);
        li.classList.remove("qt-dropping");
        li.style.translate = "";
    }

    function onPointerDown(event) {
        if (!editing || drag || event.button > 0 || !event.isPrimary) { return; }
        var li = event.target.closest(".quick-grid > li");
        if (!li || li.parentNode !== grid || isOut(li) || event.target.closest(".qt-controls")) { return; }
        drag = {
            li: li, id: event.pointerId, touch: event.pointerType === "touch",
            x0: event.clientX, y0: event.clientY, x: event.clientX, y: event.clientY,
            active: false, timer: 0, raf: 0
        };
        if (drag.touch) {
            li.classList.add("qt-pressing");
            drag.timer = window.setTimeout(startDrag, LONG_PRESS_MS);
        }
        document.addEventListener("pointermove", onPointerMove);
        document.addEventListener("pointerup", onPointerEnd);
        document.addEventListener("pointercancel", onPointerEnd);
    }

    function onPointerMove(event) {
        if (!drag || event.pointerId !== drag.id) { return; }
        drag.x = event.clientX;
        drag.y = event.clientY;
        if (!drag.active) {
            var distance = Math.hypot(drag.x - drag.x0, drag.y - drag.y0);
            if (drag.touch) {
                if (distance > 10) { release(); } // палец пошёл прокручивать страницу
                return;
            }
            if (distance < 5) { return; }
            startDrag();
            if (!drag) { return; }
        }
        if (!drag.raf) { drag.raf = window.requestAnimationFrame(frame); }
    }

    function onPointerEnd(event) {
        if (!drag || event.pointerId !== drag.id) { return; }
        if (drag.active) { finishDrag(false); } else { release(); }
    }

    function release() {
        if (!drag) { return; }
        window.clearTimeout(drag.timer);
        if (drag.raf) { window.cancelAnimationFrame(drag.raf); }
        drag.li.classList.remove("qt-pressing");
        document.removeEventListener("pointermove", onPointerMove);
        document.removeEventListener("pointerup", onPointerEnd);
        document.removeEventListener("pointercancel", onPointerEnd);
        drag = null;
    }

    function startDrag() {
        var li = drag.li;
        window.clearTimeout(drag.timer);
        li.classList.remove("qt-pressing");
        if (!li.isConnected || isOut(li)) { release(); return; }
        grid.classList.add("qt-settled");
        drag.active = true;
        drag.before = current();
        /* Плитка могла ещё лететь после прошлой перестановки: начинаем с того места, где она видна. */
        var visual = center(li.getBoundingClientRect());
        stopMotion(li);
        var layout = center(li.getBoundingClientRect());
        drag.dx0 = visual.x - layout.x;
        drag.dy0 = visual.y - layout.y;
        drag.left0 = li.offsetLeft;
        drag.top0 = li.offsetTop;
        li.classList.add("qt-dragging");
        section.classList.add("qt-is-dragging");
        try { li.setPointerCapture(drag.id); } catch (error) { /* указатель уже отпущен */ }
        frame();
    }

    function offsetFor(li) {
        return {
            x: drag.x - drag.x0 + drag.dx0 - (li.offsetLeft - drag.left0),
            y: drag.y - drag.y0 + drag.dy0 - (li.offsetTop - drag.top0)
        };
    }

    function frame() {
        if (!drag || !drag.active) { return; }
        drag.raf = 0;
        var li = drag.li;
        var offset = offsetFor(li);
        var cx = li.offsetLeft + li.offsetWidth / 2 + offset.x;
        var cy = li.offsetTop + li.offsetHeight / 2 + offset.y;
        var visible = visibleItems();
        var from = visible.indexOf(li);
        var best = from;
        var bestDistance = Infinity;
        visible.forEach(function (other, index) {
            var ox = other.offsetLeft + other.offsetWidth / 2 - cx;
            var oy = other.offsetTop + other.offsetHeight / 2 - cy;
            var distance = ox * ox + oy * oy;
            if (distance < bestDistance) { bestDistance = distance; best = index; }
        });
        if (best !== from) {
            flip(function () { place(li, best); refresh(); }, li);
            offset = offsetFor(li);
        }
        li.style.translate = offset.x + "px " + offset.y + "px";
    }

    function finishDrag(revert) {
        var state = drag;
        var li = state.li;
        if (!state.active) { release(); return; }
        if (revert) {
            var x = li.offsetLeft;
            var y = li.offsetTop;
            var offset = offsetFor(li);
            flip(function () { render(state.before); }, li);
            li.style.translate = (offset.x + x - li.offsetLeft) + "px " + (offset.y + y - li.offsetTop) + "px";
        }
        release();
        section.classList.remove("qt-is-dragging");
        li.classList.remove("qt-dragging");
        if (reduced()) {
            li.style.translate = "";
        } else {
            li.classList.add("qt-dropping");
            li.getBoundingClientRect(); // фиксируем текущее смещение, чтобы переход начался с него
            li.style.translate = "0px 0px";
            var cleanup = function (event) {
                if (event && (event.target !== li || event.propertyName !== "translate")) { return; }
                window.clearTimeout(li.qtDropTimer);
                li.removeEventListener("transitionend", cleanup);
                if (li.classList.contains("qt-dragging")) { return; }
                li.classList.remove("qt-dropping");
                li.style.translate = "";
            };
            li.addEventListener("transitionend", cleanup);
            window.clearTimeout(li.qtDropTimer);
            li.qtDropTimer = window.setTimeout(cleanup, 800);
        }
        refresh();
        if (!revert && !same(state.before, current())) {
            remember(state.before);
            save();
            var visible = visibleItems();
            report(fmt(msg.msgPosition, { title: titleOf(li), position: visible.indexOf(li) + 1, total: visible.length }));
        }
    }

    grid.addEventListener("pointerdown", onPointerDown);
    /* На сенсорном экране после долгого нажатия плитку тащат, а не прокручивают страницу. */
    grid.addEventListener("touchmove", function (event) {
        if (drag && drag.active && event.cancelable) { event.preventDefault(); }
    }, { passive: false });

    /* ---------- Клавиатура ---------- */

    document.addEventListener("keydown", function (event) {
        if (event.key === "Escape") {
            if (drag && drag.active) { event.preventDefault(); finishDrag(true); return; }
            if (editing && section.contains(document.activeElement)) { setEditing(false); focusQuietly(toggle); }
            return;
        }
        var isZ = event.code === "KeyZ" || event.key === "z" || event.key === "Z";
        if (!isZ || !(event.ctrlKey || event.metaKey) || event.shiftKey || event.altKey) { return; }
        if (!undoStack.length || !(editing || toast.classList.contains("is-visible"))) { return; }
        if (event.target.closest && event.target.closest("input, textarea, select, [contenteditable]")) { return; }
        event.preventDefault();
        undo();
    });

    /* ---------- Запуск ---------- */

    var saved = load();
    if (saved) { render(saved); }
    refresh();
    tools.hidden = false;
    unpend();
}());
