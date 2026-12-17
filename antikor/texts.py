"""Тексты бота на четырёх языках, список регионов и тексты для сотрудника.

Чтобы поменять формулировку, достаточно исправить строку здесь и перезапустить бота.
Подписи кнопок короткие, чтобы полностью помещаться даже на узком экране телефона:
кнопки во всю ширину — до 26 символов, кнопки регионов (по две в ряд) — до 17.
"""

LANGUAGES = [
    ("uz-latn", "Oʻzbekcha (lotin)"),
    ("uz-cyrl", "Ўзбекча (кирилл)"),
    ("ru", "Русский"),
    ("en", "English"),
]
LANGUAGE_CODES = [code for code, _label in LANGUAGES]
DEFAULT_LANGUAGE = "ru"

CHOOSE_LANGUAGE = "🌐 Tilni tanlang · Тилни танланг\nВыберите язык · Choose a language"

# Код региона → {язык: (подпись кнопки, полное название)}.
# Порядок: г. Ташкент, Ташкентская область, остальные области, Республика Каракалпакстан.
REGIONS = [
    (
        "tashkent_city",
        {
            "uz-latn": ("Toshkent shahri", "Toshkent shahri"),
            "uz-cyrl": ("Тошкент шаҳри", "Тошкент шаҳри"),
            "ru": ("г. Ташкент", "город Ташкент"),
            "en": ("Tashkent city", "Tashkent city"),
        },
    ),
    (
        "tashkent_region",
        {
            "uz-latn": ("Toshkent viloyati", "Toshkent viloyati"),
            "uz-cyrl": ("Тошкент вилояти", "Тошкент вилояти"),
            "ru": ("Ташкентская обл.", "Ташкентская область"),
            "en": ("Tashkent region", "Tashkent region"),
        },
    ),
    (
        "andijan",
        {
            "uz-latn": ("Andijon", "Andijon viloyati"),
            "uz-cyrl": ("Андижон", "Андижон вилояти"),
            "ru": ("Андижан", "Андижанская область"),
            "en": ("Andijan", "Andijan region"),
        },
    ),
    (
        "bukhara",
        {
            "uz-latn": ("Buxoro", "Buxoro viloyati"),
            "uz-cyrl": ("Бухоро", "Бухоро вилояти"),
            "ru": ("Бухара", "Бухарская область"),
            "en": ("Bukhara", "Bukhara region"),
        },
    ),
    (
        "jizzakh",
        {
            "uz-latn": ("Jizzax", "Jizzax viloyati"),
            "uz-cyrl": ("Жиззах", "Жиззах вилояти"),
            "ru": ("Джизак", "Джизакская область"),
            "en": ("Jizzakh", "Jizzakh region"),
        },
    ),
    (
        "kashkadarya",
        {
            "uz-latn": ("Qashqadaryo", "Qashqadaryo viloyati"),
            "uz-cyrl": ("Қашқадарё", "Қашқадарё вилояти"),
            "ru": ("Кашкадарья", "Кашкадарьинская область"),
            "en": ("Kashkadarya", "Kashkadarya region"),
        },
    ),
    (
        "navoi",
        {
            "uz-latn": ("Navoiy", "Navoiy viloyati"),
            "uz-cyrl": ("Навоий", "Навоий вилояти"),
            "ru": ("Навои", "Навоийская область"),
            "en": ("Navoi", "Navoi region"),
        },
    ),
    (
        "namangan",
        {
            "uz-latn": ("Namangan", "Namangan viloyati"),
            "uz-cyrl": ("Наманган", "Наманган вилояти"),
            "ru": ("Наманган", "Наманганская область"),
            "en": ("Namangan", "Namangan region"),
        },
    ),
    (
        "samarkand",
        {
            "uz-latn": ("Samarqand", "Samarqand viloyati"),
            "uz-cyrl": ("Самарқанд", "Самарқанд вилояти"),
            "ru": ("Самарканд", "Самаркандская область"),
            "en": ("Samarkand", "Samarkand region"),
        },
    ),
    (
        "surkhandarya",
        {
            "uz-latn": ("Surxondaryo", "Surxondaryo viloyati"),
            "uz-cyrl": ("Сурхондарё", "Сурхондарё вилояти"),
            "ru": ("Сурхандарья", "Сурхандарьинская область"),
            "en": ("Surkhandarya", "Surkhandarya region"),
        },
    ),
    (
        "syrdarya",
        {
            "uz-latn": ("Sirdaryo", "Sirdaryo viloyati"),
            "uz-cyrl": ("Сирдарё", "Сирдарё вилояти"),
            "ru": ("Сырдарья", "Сырдарьинская область"),
            "en": ("Syrdarya", "Syrdarya region"),
        },
    ),
    (
        "fergana",
        {
            "uz-latn": ("Fargʻona", "Fargʻona viloyati"),
            "uz-cyrl": ("Фарғона", "Фарғона вилояти"),
            "ru": ("Фергана", "Ферганская область"),
            "en": ("Fergana", "Fergana region"),
        },
    ),
    (
        "khorezm",
        {
            "uz-latn": ("Xorazm", "Xorazm viloyati"),
            "uz-cyrl": ("Хоразм", "Хоразм вилояти"),
            "ru": ("Хорезм", "Хорезмская область"),
            "en": ("Khorezm", "Khorezm region"),
        },
    ),
    (
        "karakalpakstan",
        {
            "uz-latn": ("Qoraqalpogʻiston", "Qoraqalpogʻiston Respublikasi"),
            "uz-cyrl": ("Қорақалпоғистон", "Қорақалпоғистон Республикаси"),
            "ru": ("Каракалпакстан", "Республика Каракалпакстан"),
            "en": ("Karakalpakstan", "Republic of Karakalpakstan"),
        },
    ),
]
REGION_CODES = [code for code, _names in REGIONS]
_REGION_INDEX = dict(REGIONS)

TEXTS = {
    "ru": {
        "welcome": "Здравствуйте! Это официальный бот Фонда для сообщений о фактах коррупции.\n\n"
        "Заполните, пожалуйста, 4 шага: Ф. И. О., телефон, регион и текст обращения.",
        "privacy": "🔒 Все ваши данные конфиденциальны и не передаются третьим лицам.\n"
        "⚠️ Без указания точных данных мы не сможем найти вас и оказать помощь.",
        "ask_name": "<b>Шаг 1 из 4.</b> Введите вашу фамилию, имя и отчество:",
        "bad_name": "Пожалуйста, введите Ф. И. О. текстом (от 3 до 150 символов).",
        "ask_phone": "<b>Шаг 2 из 4.</b> Укажите номер телефона для связи: нажмите кнопку "
        "«📱 Отправить мой номер» внизу или введите номер, например +998 90 123 45 67.",
        "share_phone": "📱 Отправить мой номер",
        "bad_phone": "Не удалось распознать номер. Введите его в формате +998 90 123 45 67 "
        "или нажмите кнопку «📱 Отправить мой номер».",
        "phone_saved": "✅ Номер сохранён: {phone}",
        "ask_region": "<b>Шаг 3 из 4.</b> Выберите ваш регион:",
        "ask_text": "<b>Шаг 4 из 4.</b> Опишите ситуацию одним сообщением (до {limit} символов): "
        "что произошло, где и когда, кто участвовал.\n\n"
        "Фото и документы можно будет отправить после отправки обращения.",
        "text_too_short": "Текст слишком короткий. Опишите ситуацию подробнее.",
        "text_too_long": "Текст слишком длинный: {length} символов, допускается до {limit}. Сократите его — "
        "дополнения можно будет отправить отдельными сообщениями после отправки обращения.",
        "text_only": "Пожалуйста, сначала опишите обращение текстом. "
        "Фото и документы можно будет отправить после отправки обращения.",
        "summary": "📋 <b>Проверьте данные обращения</b>\n\n"
        "👤 Ф. И. О.: {name}\n📞 Телефон: {phone}\n📍 Регион: {region}\n💬 Telegram: {username}\n\n"
        "📝 Текст обращения:\n{text}\n\n<b>Всё верно?</b>",
        "not_specified": "не указан",
        "confirm_yes": "✅ Да, отправить обращение",
        "confirm_no": "✏️ Нет, начать заново",
        "restarted": "Хорошо, заполним заново.",
        "sent": "✅ Ваше обращение №{number} успешно отправлено. Ожидайте ответа.\n\n"
        "Если хотите что-то добавить (уточнения, фото, документы), просто отправьте сюда — "
        "мы передадим это вместе с обращением.",
        "new_appeal": "📝 Новое обращение",
        "followup_saved": "✅ Передано вместе с обращением №{number}.",
        "reply_header": "💬 Ответ по обращению №{number}:",
        "button_expired": "Эта кнопка уже неактуальна.",
        "use_buttons": "Пожалуйста, выберите вариант с помощью кнопок выше.",
        "start_hint": "Чтобы отправить обращение, нажмите /start",
        "your_id": "Ваш Telegram ID: <code>{id}</code>",
        "command_start": "Новое обращение",
    },
    "uz-latn": {
        "welcome": "Assalomu alaykum! Bu Jamgʻarmaning korrupsiya holatlari haqida xabar berish uchun rasmiy boti.\n\n"
        "Iltimos, 4 ta qadamni toʻldiring: F. I. Sh., telefon raqami, hudud va murojaat matni.",
        "privacy": "🔒 Barcha maʼlumotlaringiz maxfiy saqlanadi va uchinchi shaxslarga berilmaydi.\n"
        "⚠️ Aniq maʼlumotlar koʻrsatilmasa, biz sizni topa olmaymiz va yordam bera olmaymiz.",
        "ask_name": "<b>1/4-qadam.</b> Familiya, ism va otangizning ismini kiriting:",
        "bad_name": "Iltimos, F. I. Sh.ni matn koʻrinishida kiriting (3 tadan 150 tagacha belgi).",
        "ask_phone": "<b>2/4-qadam.</b> Bogʻlanish uchun telefon raqamingizni koʻrsating: pastdagi "
        "«📱 Raqamimni yuborish» tugmasini bosing yoki raqamni kiriting, masalan: +998 90 123 45 67.",
        "share_phone": "📱 Raqamimni yuborish",
        "bad_phone": "Raqam aniqlanmadi. Uni +998 90 123 45 67 koʻrinishida kiriting "
        "yoki «📱 Raqamimni yuborish» tugmasini bosing.",
        "phone_saved": "✅ Raqam saqlandi: {phone}",
        "ask_region": "<b>3/4-qadam.</b> Hududingizni tanlang:",
        "ask_text": "<b>4/4-qadam.</b> Vaziyatni bitta xabarda yozing ({limit} belgigacha): "
        "nima sodir boʻldi, qayerda va qachon, kimlar ishtirok etdi.\n\n"
        "Rasm va hujjatlarni murojaat yuborilgandan keyin joʻnatishingiz mumkin.",
        "text_too_short": "Matn juda qisqa. Vaziyatni batafsilroq yozing.",
        "text_too_long": "Matn juda uzun: {length} ta belgi, ruxsat etilgani — {limit} tagacha. Uni qisqartiring — "
        "qoʻshimchalarni murojaat yuborilgandan keyin alohida xabarlarda joʻnatishingiz mumkin.",
        "text_only": "Iltimos, avval murojaatni matn koʻrinishida yozing. "
        "Rasm va hujjatlarni murojaat yuborilgandan keyin joʻnatishingiz mumkin.",
        "summary": "📋 <b>Murojaat maʼlumotlarini tekshiring</b>\n\n"
        "👤 F. I. Sh.: {name}\n📞 Telefon: {phone}\n📍 Hudud: {region}\n💬 Telegram: {username}\n\n"
        "📝 Murojaat matni:\n{text}\n\n<b>Hammasi toʻgʻrimi?</b>",
        "not_specified": "koʻrsatilmagan",
        "confirm_yes": "✅ Ha, murojaatni yuborish",
        "confirm_no": "✏️ Yoʻq, qaytadan boshlash",
        "restarted": "Yaxshi, qaytadan toʻldiramiz.",
        "sent": "✅ №{number} murojaatingiz muvaffaqiyatli yuborildi. Javobni kuting.\n\n"
        "Qoʻshimcha maʼlumot (aniqlik, rasm, hujjat) bermoqchi boʻlsangiz, shu yerga yuboring — "
        "biz uni murojaatingizga qoʻshib beramiz.",
        "new_appeal": "📝 Yangi murojaat",
        "followup_saved": "✅ №{number} murojaatga qoʻshildi.",
        "reply_header": "💬 №{number} murojaat boʻyicha javob:",
        "button_expired": "Bu tugma endi amal qilmaydi.",
        "use_buttons": "Iltimos, yuqoridagi tugmalar yordamida tanlang.",
        "start_hint": "Murojaat yuborish uchun /start ni bosing",
        "your_id": "Sizning Telegram ID raqamingiz: <code>{id}</code>",
        "command_start": "Yangi murojaat",
    },
    "uz-cyrl": {
        "welcome": "Ассалому алайкум! Бу Жамғарманинг коррупция ҳолатлари ҳақида хабар бериш учун расмий боти.\n\n"
        "Илтимос, 4 та қадамни тўлдиринг: Ф. И. Ш., телефон рақами, ҳудуд ва мурожаат матни.",
        "privacy": "🔒 Барча маълумотларингиз махфий сақланади ва учинчи шахсларга берилмайди.\n"
        "⚠️ Аниқ маълумотлар кўрсатилмаса, биз сизни топа олмаймиз ва ёрдам бера олмаймиз.",
        "ask_name": "<b>1/4-қадам.</b> Фамилия, исм ва отангизнинг исмини киритинг:",
        "bad_name": "Илтимос, Ф. И. Ш.ни матн кўринишида киритинг (3 тадан 150 тагача белги).",
        "ask_phone": "<b>2/4-қадам.</b> Боғланиш учун телефон рақамингизни кўрсатинг: пастдаги "
        "«📱 Рақамимни юбориш» тугмасини босинг ёки рақамни киритинг, масалан: +998 90 123 45 67.",
        "share_phone": "📱 Рақамимни юбориш",
        "bad_phone": "Рақам аниқланмади. Уни +998 90 123 45 67 кўринишида киритинг "
        "ёки «📱 Рақамимни юбориш» тугмасини босинг.",
        "phone_saved": "✅ Рақам сақланди: {phone}",
        "ask_region": "<b>3/4-қадам.</b> Ҳудудингизни танланг:",
        "ask_text": "<b>4/4-қадам.</b> Вазиятни битта хабарда ёзинг ({limit} белгигача): "
        "нима содир бўлди, қаерда ва қачон, кимлар иштирок этди.\n\n"
        "Расм ва ҳужжатларни мурожаат юборилгандан кейин жўнатишингиз мумкин.",
        "text_too_short": "Матн жуда қисқа. Вазиятни батафсилроқ ёзинг.",
        "text_too_long": "Матн жуда узун: {length} та белги, рухсат этилгани — {limit} тагача. Уни қисқартиринг — "
        "қўшимчаларни мурожаат юборилгандан кейин алоҳида хабарларда жўнатишингиз мумкин.",
        "text_only": "Илтимос, аввал мурожаатни матн кўринишида ёзинг. "
        "Расм ва ҳужжатларни мурожаат юборилгандан кейин жўнатишингиз мумкин.",
        "summary": "📋 <b>Мурожаат маълумотларини текширинг</b>\n\n"
        "👤 Ф. И. Ш.: {name}\n📞 Телефон: {phone}\n📍 Ҳудуд: {region}\n💬 Telegram: {username}\n\n"
        "📝 Мурожаат матни:\n{text}\n\n<b>Ҳаммаси тўғрими?</b>",
        "not_specified": "кўрсатилмаган",
        "confirm_yes": "✅ Ҳа, мурожаатни юбориш",
        "confirm_no": "✏️ Йўқ, қайтадан бошлаш",
        "restarted": "Яхши, қайтадан тўлдирамиз.",
        "sent": "✅ №{number} мурожаатингиз муваффақиятли юборилди. Жавобни кутинг.\n\n"
        "Қўшимча маълумот (аниқлик, расм, ҳужжат) бермоқчи бўлсангиз, шу ерга юборинг — "
        "биз уни мурожаатингизга қўшиб берамиз.",
        "new_appeal": "📝 Янги мурожаат",
        "followup_saved": "✅ №{number} мурожаатга қўшилди.",
        "reply_header": "💬 №{number} мурожаат бўйича жавоб:",
        "button_expired": "Бу тугма энди амал қилмайди.",
        "use_buttons": "Илтимос, юқоридаги тугмалар ёрдамида танланг.",
        "start_hint": "Мурожаат юбориш учун /start ни босинг",
        "your_id": "Сизнинг Telegram ID рақамингиз: <code>{id}</code>",
        "command_start": "Янги мурожаат",
    },
    "en": {
        "welcome": "Hello! This is the Fund's official bot for reporting corruption.\n\n"
        "Please complete 4 steps: full name, phone number, region and the text of your report.",
        "privacy": "🔒 All your data is confidential and is not shared with third parties.\n"
        "⚠️ Without accurate details we will not be able to find you and help.",
        "ask_name": "<b>Step 1 of 4.</b> Enter your full name (surname, first name, patronymic):",
        "bad_name": "Please enter your full name as text (3 to 150 characters).",
        "ask_phone": "<b>Step 2 of 4.</b> Provide a contact phone number: tap «📱 Share my number» below "
        "or type the number, e.g. +998 90 123 45 67.",
        "share_phone": "📱 Share my number",
        "bad_phone": "We could not recognise the number. Enter it as +998 90 123 45 67 or tap «📱 Share my number».",
        "phone_saved": "✅ Number saved: {phone}",
        "ask_region": "<b>Step 3 of 4.</b> Choose your region:",
        "ask_text": "<b>Step 4 of 4.</b> Describe the situation in one message (up to {limit} characters): "
        "what happened, where and when, who was involved.\n\n"
        "You can send photos and documents after submitting the report.",
        "text_too_short": "The text is too short. Please describe the situation in more detail.",
        "text_too_long": "The text is too long: {length} characters, the limit is {limit}. Please shorten it — "
        "you can send additions as separate messages after submitting the report.",
        "text_only": "Please describe your report in text first. "
        "You can send photos and documents after submitting it.",
        "summary": "📋 <b>Please check your report</b>\n\n"
        "👤 Full name: {name}\n📞 Phone: {phone}\n📍 Region: {region}\n💬 Telegram: {username}\n\n"
        "📝 Report:\n{text}\n\n<b>Is everything correct?</b>",
        "not_specified": "not set",
        "confirm_yes": "✅ Yes, send my report",
        "confirm_no": "✏️ No, start over",
        "restarted": "OK, let's start over.",
        "sent": "✅ Your report No. {number} has been sent. Please wait for a reply.\n\n"
        "If you want to add anything (details, photos, documents), just send it here — "
        "we will attach it to your report.",
        "new_appeal": "📝 New report",
        "followup_saved": "✅ Added to report No. {number}.",
        "reply_header": "💬 Reply to report No. {number}:",
        "button_expired": "This button is no longer active.",
        "use_buttons": "Please choose an option using the buttons above.",
        "start_hint": "To send a report, tap /start",
        "your_id": "Your Telegram ID: <code>{id}</code>",
        "command_start": "New report",
    },
}

# Тексты для ответственного сотрудника (всегда на русском).
OPERATOR = {
    "card": "🆕 <b>Обращение №{number}</b>\n📅 {date}\n\n"
    "👤 <b>Ф. И. О.:</b> {name}\n📞 <b>Телефон:</b> {phone}\n💬 <b>Telegram:</b> {telegram}\n"
    "📍 <b>Регион:</b> {region}\n🌐 <b>Язык:</b> {language}\n\n"
    "📝 <b>Текст обращения:</b>\n{text}\n\n"
    "↩️ <i>Чтобы ответить заявителю или задать вопрос, ответьте (Reply) на это сообщение "
    "или на любое дополнение к нему.</i>",
    "followup": "✉️ <b>Дополнение к обращению №{number}</b> · {name}",
    "delivered": "✅ Отправлено заявителю (обращение №{number}).",
    "blocked": "❌ Не доставлено: заявитель заблокировал бота или удалил чат (обращение №{number}).",
    "failed": "❌ Не удалось отправить заявителю (обращение №{number}): {error}",
    "how_to_reply": "ℹ️ Чтобы написать заявителю, нажмите на карточку обращения или на дополнение к нему, "
    "выберите «Ответить» (Reply) и отправьте сообщение. Сообщения без «Ответить» заявителю не уходят.",
}


def t(lang: str | None, key: str, **kwargs) -> str:
    texts = TEXTS.get(lang or "", TEXTS[DEFAULT_LANGUAGE])
    value = texts[key]
    return value.format(**kwargs) if kwargs else value


def all_texts(key: str) -> set[str]:
    return {texts[key] for texts in TEXTS.values()}


def region_button(code: str, lang: str) -> str:
    return _REGION_INDEX[code][lang][0]


def region_name(code: str, lang: str) -> str:
    names = _REGION_INDEX.get(code)
    return names[lang][1] if names else code


def language_label(code: str) -> str:
    return dict(LANGUAGES).get(code, code)
