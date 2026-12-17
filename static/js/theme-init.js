// Выполняется в <head> до отрисовки страницы:
// 1) отмечает, что JavaScript доступен (без него мобильное меню просто показывается раскрытым);
// 2) применяет выбранную посетителем тему, чтобы не было «мигания».
// Без выбора используется тема устройства (prefers-color-scheme).
(function () {
    "use strict";
    var root = document.documentElement;
    root.classList.add("js");
    try {
        var theme = window.localStorage.getItem("theme");
        if (theme === "dark" || theme === "light") {
            root.setAttribute("data-theme", theme);
        }
    } catch (e) { /* localStorage недоступен — используем тему устройства */ }
})();
