// Выполняется в <head> до отрисовки страницы:
// 1) отмечает, что JavaScript доступен (без него мобильное меню просто показывается раскрытым);
// 2) применяет выбранную посетителем тему, чтобы не было «мигания».
//    Без выбора используется тема устройства (prefers-color-scheme);
// 3) если посетитель менял порядок быстрых ссылок, прячет их до применения порядка (motion.js);
// 4) задаёт направление перехода между страницами (вперёд / назад) — для View Transitions.
(function () {
    "use strict";
    var root = document.documentElement;
    root.classList.add("js");
    try {
        var theme = window.localStorage.getItem("theme");
        if (theme === "dark" || theme === "light") {
            root.setAttribute("data-theme", theme);
        }
        if (window.localStorage.getItem("quick-tiles:" + root.lang)) {
            root.classList.add("qt-pending");
            // Страховка: даже если motion.js не загрузится, плитки появятся.
            window.setTimeout(function () { root.classList.remove("qt-pending"); }, 1500);
        }
    } catch (e) { /* localStorage недоступен — используем тему устройства */ }

    // Направление перехода записывает motion.js при нажатии на вкладку, номер страницы или язык.
    // Кнопки браузера «назад» / «вперёд» определяются через Navigation API.
    window.addEventListener("pagereveal", function (event) {
        var transition = event.viewTransition;
        if (!transition || !transition.types) { return; }
        var direction = null;
        try {
            var stored = JSON.parse(window.sessionStorage.getItem("vt-direction") || "null");
            window.sessionStorage.removeItem("vt-direction");
            if (stored && stored.url === window.location.href && Date.now() - stored.time < 10000) {
                direction = stored.direction;
            }
        } catch (e) { /* sessionStorage недоступен */ }
        if (!direction && window.navigation && window.navigation.activation) {
            var activation = window.navigation.activation;
            if (activation.navigationType === "traverse" && activation.from && activation.entry) {
                direction = activation.entry.index < activation.from.index ? "backward" : "forward";
            }
        }
        if (direction === "forward" || direction === "backward") {
            transition.types.add(direction);
        }
    });
})();
