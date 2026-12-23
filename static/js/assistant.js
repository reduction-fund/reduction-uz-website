/* «Помощник»: окно с готовыми ответами и разделами сайта.

   Сервер (/assistant/) присылает экран в виде списка блоков и кнопок, здесь из него
   собираются элементы страницы. Тексты вставляются только через textContent.
   Переписка хранится лишь в этой вкладке браузера (sessionStorage) и стирается кнопкой
   «Очистить диалог» или при закрытии вкладки. Если сервер недоступен, сайт работает как обычно. */
(function () {
    "use strict";

    var root = document.querySelector("[data-assistant]");
    if (!root || !window.fetch || !window.HTMLDialogElement) return;

    var launcher = root.querySelector(".assistant-launcher");
    var api = root.dataset.api;
    var STORE = "assistant:" + root.dataset.lang;
    var KEEP = 20;           // сколько последних экранов помнить
    var TIMEOUT = 12000;
    var phone = window.matchMedia("(max-width: 640px)");
    // Те же признаки проверяет сервер (assistant/search.py): такой текст даже не отправляем
    var PERSONAL = [
        /(^|\D)(\d[ -]?){13,18}\d(?!\d)/,
        /(^|[^A-Za-zА-Яа-я])[A-Za-zА-Яа-я]{2}\s?№?\s?\d{7}(?!\d)/,
        /(^|\D)998[\s()-]*(\d[\s()-]*){9}(?!\d)/,
        /[\w.+-]+@[\w-]+\.[a-z]{2,}/i
    ];

    var panel, log, input, backButton, strings = {};
    var turns = [];          // показанные экраны: {user: текст, data: ответ сервера}
    var busy = null;         // текущий запрос
    var styles = null;

    /* ---------- Помощники ---------- */

    function make(tag, className, text) {
        var node = document.createElement(tag);
        if (className) node.className = className;
        if (text) node.textContent = text;
        return node;
    }

    function icon(name) {
        var svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
        var use = document.createElementNS("http://www.w3.org/2000/svg", "use");
        svg.setAttribute("class", "icon");
        svg.setAttribute("aria-hidden", "true");
        svg.setAttribute("focusable", "false");
        use.setAttribute("href", root.dataset.icons + "#" + name);
        svg.appendChild(use);
        return svg;
    }

    function safeUrl(url) {
        return /^(https?:\/\/|\/(?!\/)|tel:|mailto:|#)/i.test(url || "") ? url : "";
    }

    function anchor(url, text, className) {
        var link = make("a", className, text);
        link.href = safeUrl(url) || "#";
        if (/^https?:/i.test(url)) {
            link.target = "_blank";
            link.rel = "noopener noreferrer";
            link.appendChild(make("span", "visually-hidden", " (" + strings.newtab + ")"));
        }
        if (url === root.dataset.operator) link.setAttribute("data-operator-link", "");
        return link;
    }

    function runs(parent, list) {
        (list || []).forEach(function (run) {
            var target = parent;
            if (run.href && safeUrl(run.href)) target = parent.appendChild(anchor(run.href, ""));
            if (run.b) target = target.appendChild(document.createElement("strong"));
            // Скрытая подпись «откроется в новой вкладке» остаётся последней
            target.insertBefore(document.createTextNode(run.t), target.querySelector(":scope > .visually-hidden"));
        });
        return parent;
    }

    /* ---------- Блоки ответа ---------- */

    function lawBlock(block) {
        var card = make("div", "assistant-law");
        var head = card.appendChild(make("p", "assistant-law__head"));
        head.appendChild(icon("scale"));
        head.appendChild(document.createTextNode(strings.basis));
        card.appendChild(make("p", "", block.title));
        if (block.points) card.appendChild(make("p", "", block.points));
        if (block.note) card.appendChild(make("p", "assistant-small", block.note));
        var links = card.appendChild(make("p", "assistant-law__links"));
        if (block.node) links.appendChild(nodeButton({ label: strings.points, node: block.node }, ""));
        links.appendChild(anchor(block.url, strings.lex));
        return card;
    }

    var BLOCKS = {
        p: function (block) { return runs(make("p"), block.runs); },
        h: function (block) { return make("h4", "", block.text); },
        note: function (block) {
            var note = make("p", "assistant-small", block.text);
            if (block.url) {
                note.appendChild(document.createTextNode(" "));
                note.appendChild(anchor(block.url, strings.source));
            }
            return note;
        },
        facts: function (block) {
            var list = make("dl", "assistant-facts");
            block.items.forEach(function (item) {
                var row = list.appendChild(make("div"));
                if (item.name) row.appendChild(make("dt", "", item.name));
                var value = row.appendChild(make("dd"));
                if (item.href) value.appendChild(anchor(item.href, item.value));
                else value.textContent = item.value;
            });
            return list;
        },
        link: function (block) {
            var line = make("p", "assistant-link");
            line.appendChild(icon(block.icon || "external"));
            line.appendChild(anchor(block.url, block.label));
            return line;
        },
        quote: function (block) {
            var quote = make("blockquote", "assistant-quote");
            var text = quote.appendChild(make("p", "", block.text));
            text.lang = block.lang;
            quote.appendChild(anchor(block.url, strings.clause));
            return quote;
        },
        law: lawBlock
    };
    ["ul", "ol"].forEach(function (tag) {
        BLOCKS[tag] = function (block) {
            var list = make(tag);
            block.items.forEach(function (item) { list.appendChild(runs(make("li"), item)); });
            return list;
        };
    });

    /* ---------- Кнопки ---------- */

    function nodeButton(item, className) {
        var button = make("button", className);
        button.type = "button";
        if (item.icon) button.appendChild(icon(item.icon));
        button.appendChild(make("span", "", item.label));
        button.addEventListener("click", function (event) {
            open(item.node, item.label, event.detail === 0);
        });
        return button;
    }

    function choices(list, tiles, title) {
        var box = document.createDocumentFragment();
        if (!list || !list.length) return box;
        if (title) box.appendChild(make("p", "assistant-choices__title", title));
        var holder = box.appendChild(make("ul", "assistant-choices" + (tiles ? " assistant-choices--tiles" : "")));
        list.forEach(function (item) {
            var style = "assistant-choice" + (item.style === "primary" ? " assistant-choice--primary" : "");
            var control;
            if (item.node) {
                control = nodeButton(item, style);
            } else {
                control = anchor(item.url, item.label, style);
                if (item.icon) control.insertBefore(icon(item.icon), control.firstChild);
            }
            holder.appendChild(make("li")).appendChild(control);
        });
        return box;
    }

    function rating(topic) {
        var box = make("div", "assistant-rate");
        box.appendChild(make("span", "", strings.helpful));
        [["yes", "thumb-up"], ["no", "thumb-down"]].forEach(function (pair) {
            var button = make("button", "", "");
            button.type = "button";
            button.appendChild(icon(pair[1]));
            button.appendChild(document.createTextNode(strings[pair[0]]));
            button.addEventListener("click", function () {
                send(pair[0], topic);
                box.textContent = pair[0] === "yes" ? strings.thanks : strings.sorry;
                box.tabIndex = -1;
                box.focus({ preventScroll: true });  // нажатой кнопки больше нет
                if (pair[0] === "no" && root.dataset.operator) {
                    var operator = { label: strings.operator, url: root.dataset.operator, icon: "telegram", style: "primary" };
                    box.after(choices([operator]));
                }
                uncover(box.nextElementSibling || box);
            });
            box.appendChild(button);
        });
        return box;
    }

    /* ---------- Переписка ---------- */

    function render(turn) {
        var group = make("div", "assistant-turn");
        if (turn.user) {
            var user = group.appendChild(make("div", "assistant-msg assistant-msg--user"));
            user.appendChild(make("p", "", turn.user));
        }
        var data = turn.data;
        var message = group.appendChild(make("div", "assistant-msg"));
        message.tabIndex = -1;
        if (data.lang) message.lang = data.lang;
        var card = message.appendChild(make("div", "assistant-card"));
        if (data.title && data.node !== "home") card.appendChild(make("h3", "", data.title));
        (data.blocks || []).forEach(function (block) {
            if (BLOCKS[block.type]) card.appendChild(BLOCKS[block.type](block));
        });
        var tiles = data.layout === "tiles";
        if (data.hints && tiles) message.appendChild(choices(data.hints.buttons, false, data.hints.title));
        message.appendChild(choices(data.buttons, tiles));
        if (data.hints && !tiles) message.appendChild(choices(data.hints.buttons, false, data.hints.title));
        message.appendChild(choices(data.more));
        if (data.rate) message.appendChild(rating(data.rate));
        return group;
    }

    function show(turn, focus) {
        turns.push(turn);
        var group = log.appendChild(render(turn));
        if (turns.length > KEEP) {
            turns.shift();
            log.removeChild(log.firstElementChild);
        }
        settle(group, focus);
    }

    function settle(group, focus) {
        save();
        backButton.disabled = turns.length < 2;
        if (!group) return;
        // Новый ответ читают с начала, а не с конца
        log.scrollTop += group.getBoundingClientRect().top - log.getBoundingClientRect().top - 12;
        if (focus) group.lastElementChild.focus({ preventScroll: true });
    }

    // Прокручивает переписку вниз ровно настолько, чтобы элемент стал виден целиком
    function uncover(node) {
        log.scrollTop += Math.max(0, node.getBoundingClientRect().bottom - log.getBoundingClientRect().bottom + 16);
    }

    function save(isOpen) {
        try {
            var state = { turns: turns, open: isOpen === undefined ? panel.open : isOpen };
            sessionStorage.setItem(STORE, JSON.stringify(state));
        } catch (error) { /* хранилище недоступно: переписка просто не сохранится */ }
    }

    function restore() {
        try {
            var state = JSON.parse(sessionStorage.getItem(STORE));
            return state && Array.isArray(state.turns) ? state : null;
        } catch (error) {
            return null;
        }
    }

    function message(text, buttons) {
        return { node: "", blocks: [{ type: "p", runs: [{ t: text }] }], buttons: buttons || [] };
    }

    /* ---------- Запросы ---------- */

    function request(url, options) {
        if (busy) busy.abort();
        var control = busy = new AbortController();
        var timer = setTimeout(function () { control.timedOut = true; control.abort(); }, TIMEOUT);
        options = options || {};
        options.signal = control.signal;
        options.credentials = "omit";
        return fetch(url, options).then(function (response) {
            if (!response.ok) throw { status: response.status };
            return response.json();
        }).catch(function (error) {
            if (control.signal.aborted && !control.timedOut) throw { cancelled: true };
            throw error;
        }).finally(function () {
            clearTimeout(timer);
            if (busy === control) busy = null;
        });
    }

    // Показывает вопрос посетителя, затем ответ. repeat — как повторить запрос после сбоя.
    function exchange(user, promise, focus, repeat) {
        var pending = log.appendChild(make("div", "assistant-turn"));
        if (user) pending.appendChild(make("div", "assistant-msg assistant-msg--user")).appendChild(make("p", "", user));
        var timer = setTimeout(function () {
            var wait = pending.appendChild(make("div", "assistant-msg")).appendChild(make("div", "assistant-card assistant-wait"));
            wait.appendChild(make("span", "visually-hidden", strings.waiting));
            for (var i = 0; i < 3; i++) wait.appendChild(document.createElement("i"));
            log.scrollTop = log.scrollHeight;
        }, 250);
        log.scrollTop = log.scrollHeight;
        return promise.then(function (data) {
            pending.remove();
            show({ user: user, data: data }, focus);
        }, function (error) {
            pending.remove();
            if (error.cancelled) return;
            if (error.status === 429) return show({ user: user, data: message(strings.too_many) }, focus);
            show({ user: user, data: message(strings.failed) }, focus);
            var again = make("button", "assistant-choice");
            again.type = "button";
            again.appendChild(icon("undo"));
            again.appendChild(make("span", "", strings.retry));
            again.addEventListener("click", function () { goBack(true); repeat(); });
            log.lastElementChild.lastElementChild.appendChild(make("ul", "assistant-choices")).appendChild(make("li")).appendChild(again);
        }).finally(function () { clearTimeout(timer); });
    }

    function open(node, label, focus) {
        var path = node.split("/").map(encodeURIComponent).join("/");
        var query = node === "home" && root.dataset.page ? "?page=" + encodeURIComponent(root.dataset.page) : "";
        return exchange(label, request(api + path + "/" + query), focus, function () { open(node, label, focus); });
    }

    function ask(text) {
        if (PERSONAL.some(function (pattern) { return pattern.test(text); })) {
            // Сам текст с личными данными не показываем в переписке и не сохраняем
            show({ user: "", data: message(strings.personal) }, phone.matches);
            return;
        }
        exchange(text, request(api + "ask/", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ question: text })
        }), phone.matches, function () { ask(text); });  // на телефоне фокус на ответе убирает клавиатуру
    }

    function send(name, topic) {
        try {
            fetch(api + "event/", {
                method: "POST",
                keepalive: true,
                credentials: "omit",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ event: name, topic: topic || "" })
            }).catch(function () { /* счётчик необязателен */ });
        } catch (error) { /* то же */ }
    }

    /* ---------- Действия ---------- */

    function goBack(always) {
        if (busy) busy.abort();
        if (turns.length < 2 && !always) return;
        turns.pop();
        if (log.lastElementChild) log.lastElementChild.remove();
        settle(log.lastElementChild);
    }

    function clear() {
        if (busy) busy.abort();
        turns = [];
        log.textContent = "";
        open("home", "");
    }

    function loadStyles() {
        if (styles) return styles;
        styles = new Promise(function (resolve) {
            var link = document.createElement("link");
            link.rel = "stylesheet";
            link.href = root.dataset.css;
            link.onload = link.onerror = resolve;
            document.head.appendChild(link);
        });
        return styles;
    }

    // Клавиатура телефона закрывает нижнюю часть экрана, а окно на весь экран об этом не знает:
    // подгоняем его под видимую часть, чтобы и ответ, и поле ввода оставались на виду.
    function fit() {
        var view = window.visualViewport;
        var keyboard = panel.open && phone.matches && Math.abs(view.scale - 1) < 0.01
            && document.documentElement.clientHeight - view.height > 80;
        panel.style.top = keyboard ? view.offsetTop + "px" : "";
        panel.style.bottom = keyboard ? "auto" : "";
        panel.style.height = keyboard ? view.height + "px" : "";
    }

    function build() {
        if (panel) return;
        var content = root.querySelector("template").content.cloneNode(true);
        content.querySelectorAll("[data-key]").forEach(function (item) { strings[item.dataset.key] = item.textContent; });
        panel = content.querySelector("dialog");
        log = panel.querySelector(".assistant-log");
        input = panel.querySelector("input");
        backButton = panel.querySelector("[data-action=back]");
        root.appendChild(panel);

        panel.addEventListener("click", function (event) {
            var button = event.target.closest("[data-action]");
            if (!button) return;
            if (button.dataset.action === "back") goBack();
            if (button.dataset.action === "home") open("home", button.textContent.trim(), event.detail === 0);
            if (button.dataset.action === "clear") clear();
            if (button.dataset.action === "close") close();
        });
        panel.querySelector("form").addEventListener("submit", function (event) {
            event.preventDefault();
            var text = input.value.trim();
            if (!text) return input.focus();
            input.value = "";
            ask(text);
        });
        panel.addEventListener("keydown", function (event) {
            if (event.key === "Escape") { event.preventDefault(); close(); }
        });
        panel.addEventListener("close", closed);
        if (window.visualViewport) {
            ["resize", "scroll"].forEach(function (name) { window.visualViewport.addEventListener(name, fit); });
        }
    }

    function start(byVisitor) {
        build();
        return loadStyles().then(function () {
            if (panel.open) return;
            var state = restore();
            if (phone.matches) {
                panel.showModal();
                document.documentElement.classList.add("assistant-lock");
            } else if (byVisitor) {
                panel.show();
            } else {
                panel.open = true;  // show() забрал бы фокус у только что открытой страницы
            }
            document.documentElement.classList.add("assistant-open");
            launcher.setAttribute("aria-expanded", "true");
            if (!turns.length) {
                if (state && state.turns.length) {
                    turns = state.turns;
                    turns.forEach(function (turn) { log.appendChild(render(turn)); });
                    settle(log.lastElementChild);
                } else {
                    open("home", "");
                }
            }
            save(true);
            if (!byVisitor) return;
            // На телефоне не вызываем клавиатуру: сначала пусть посетитель увидит темы
            (phone.matches ? panel.querySelector("h2") : input).focus({ preventScroll: true });
            if (!state) send("open");
        });
    }

    function close() { panel.close(); }

    function closed() {
        document.documentElement.classList.remove("assistant-open", "assistant-lock");
        launcher.setAttribute("aria-expanded", "false");
        if (window.visualViewport) fit();
        save(false);
        launcher.focus({ preventScroll: true });
    }

    /* ---------- Запуск ---------- */

    document.documentElement.classList.add("has-assistant");
    launcher.hidden = false;
    launcher.addEventListener("click", function () { start(true); });
    ["pointerenter", "focus"].forEach(function (name) { launcher.addEventListener(name, loadStyles, { once: true }); });
    document.addEventListener("click", function (event) {
        if (event.target.closest("[data-operator-link]")) send("operator");
        var link = event.target.closest('a[href$="#assistant"]');  // ссылка из любого раздела сайта
        if (link) { event.preventDefault(); start(true); }
    });
    // Посетитель перешёл по ссылке из помощника: на большом экране окно остаётся открытым
    var previous = restore();
    if (previous && previous.open && !phone.matches) start(false);
})();
