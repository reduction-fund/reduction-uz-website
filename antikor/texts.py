"""Тексты бота на четырёх языках, список регионов и тексты для сотрудника.

Чтобы поменять формулировку, достаточно исправить строку здесь и перезапустить бота.
Подписи кнопок короткие, чтобы полностью помещаться даже на узком экране телефона:
кнопки во всю ширину — до 26 символов, кнопки регионов и районов (по две в ряд) — до 17.
Районы и города — в antikor/districts.py.
"""

from antikor.districts import district_name

LANGUAGES = [
    ("uz-latn", "Özbekça (lotin)"),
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
            "uz-latn": ("Toşkent şahri", "Toşkent şahri"),
            "uz-cyrl": ("Тошкент шаҳри", "Тошкент шаҳри"),
            "ru": ("г. Ташкент", "город Ташкент"),
            "en": ("Tashkent city", "Tashkent city"),
        },
    ),
    (
        "tashkent_region",
        {
            "uz-latn": ("Toşkent viloyati", "Toşkent viloyati"),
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
            "uz-latn": ("Qaşqadaryo", "Qaşqadaryo viloyati"),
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
            "uz-latn": ("Farğona", "Farğona viloyati"),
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
            "uz-latn": ("Qoraqalpoğiston", "Qoraqalpoğiston Respublikasi"),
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
        "welcome": "Здравствуйте! Это официальный бот Фонда для сообщений о фактах коррупции.",
        "privacy": "🔒 Все ваши данные конфиденциальны и не передаются третьим лицам.\n"
        "🤝 Пожалуйста, укажите точные данные, чтобы мы могли связаться с вами и помочь.",
        "ask_name": "<b>Шаг 1 из 5.</b> Введите вашу фамилию, имя и отчество:",
        "bad_name": "Пожалуйста, введите Ф. И. О. текстом (от 3 до 150 символов).",
        "ask_phone": "<b>Шаг 2 из 5.</b> Укажите номер телефона для связи: нажмите кнопку "
        "«📱 Отправить мой номер» внизу или введите номер, например +998 90 123 45 67.",
        "share_phone": "📱 Отправить мой номер",
        "bad_phone": "Не удалось распознать номер. Введите его в формате +998 90 123 45 67 "
        "или нажмите кнопку «📱 Отправить мой номер».",
        "phone_saved": "✅ Номер сохранён: {phone}",
        "ask_region": "<b>Шаг 3 из 5.</b> Выберите ваш регион:",
        "ask_district": "<b>Шаг 4 из 5.</b> Выберите район или город ({region}):",
        "back_to_regions": "⬅️ Другой регион",
        "ask_city_district": "<b>Шаг 4 из 5.</b> {city}: выберите район. Если ваша махалля не входит ни в один "
        "из них, нажмите «Другая часть города».",
        "other_city_part": "Другая часть города",
        "back": "⬅️ Назад",
        "ask_text": "<b>Шаг 5 из 5.</b> Опишите ситуацию одним сообщением (до {limit} символов): "
        "что произошло, где и когда, кто участвовал.\n\n"
        "Фото и документы можно будет отправить после отправки обращения.",
        "text_too_short": "Текст слишком короткий. Опишите ситуацию подробнее.",
        "text_too_long": "Текст слишком длинный: {length} символов, допускается до {limit}. Сократите его — "
        "дополнения можно будет отправить отдельными сообщениями после отправки обращения.",
        "text_only": "Пожалуйста, сначала опишите обращение текстом. "
        "Фото и документы можно будет отправить после отправки обращения.",
        "summary": "📋 <b>Проверьте данные обращения</b>\n\n"
        "👤 Ф. И. О.: {name}\n📞 Телефон: {phone}\n📍 Регион: {region}\n\n"
        "📝 Текст обращения:\n{text}\n\n<b>Всё верно?</b>",
        "confirm_yes": "✅ Подтвердить и отправить",
        "confirm_no": "✏️ Отменить и заполнить заново",
        "restarted": "Хорошо, заполним заново.",
        "sent": "✅ Ваша заявка №{number} принята и обрабатывается.\n\n"
        "Если хотите что-то добавить (уточнения, фото, документы), просто отправьте сюда — "
        "мы передадим это вместе с обращением.",
        "new_appeal": "📝 Новое обращение",
        "reply_header": "💬 Ответ по обращению №{number}:",
        "button_expired": "Эта кнопка уже неактуальна.",
        "use_buttons": "Пожалуйста, выберите вариант с помощью кнопок выше.",
        "start_hint": "Чтобы отправить обращение, нажмите /start",
        "your_id": "Ваш Telegram ID: <code>{id}</code>",
        "command_start": "Новое обращение",
        "taken": "🟡 Ваше обращение №{number} принято в работу. Ответ придёт в этот чат.",
        "closed": "✅ Ваше обращение №{number} рассмотрено и закрыто. Если у вас возник новый вопрос, "
        "вы можете подать новое обращение через команду /start",
        "closed_followup": "Обращение №{number} закрыто, сообщения по нему больше не принимаются. "
        "Если у вас новый вопрос, подайте новое обращение: нажмите /start.",
        "choose_appeal": "У вас несколько открытых обращений. К какому из них относится это сообщение?",
        "appeal_chosen": "📨 Сообщение передано в обращение №{number}.",
    },
    "uz-latn": {
        "welcome": "Assalomu alaykum! Bu Jamğarmaning korrupsiya holatlari haqida xabar beriş uçun rasmiy boti.",
        "privacy": "🔒 Barça maʼlumotlaringiz maxfiy saqlanadi va uçinçi şaxslarga berilmaydi.\n"
        "🤝 Iltimos, aniq maʼlumotlarni körsating, şunda biz siz bilan boğlanib, yordam bera olamiz.",
        "ask_name": "<b>1/5-qadam.</b> Familiya, ism va otangizning ismini kiriting:",
        "bad_name": "Iltimos, F. I. Ş.ni matn körinişida kiriting (3 tadan 150 tagaça belgi).",
        "ask_phone": "<b>2/5-qadam.</b> Boğlaniş uçun telefon raqamingizni körsating: pastdagi "
        "«📱 Raqamimni yuboriş» tugmasini bosing yoki raqamni kiriting, masalan: +998 90 123 45 67.",
        "share_phone": "📱 Raqamimni yuboriş",
        "bad_phone": "Raqam aniqlanmadi. Uni +998 90 123 45 67 körinişida kiriting "
        "yoki «📱 Raqamimni yuboriş» tugmasini bosing.",
        "phone_saved": "✅ Raqam saqlandi: {phone}",
        "ask_region": "<b>3/5-qadam.</b> Hududingizni tanlang:",
        "ask_district": "<b>4/5-qadam.</b> Tuman yoki şaharni tanlang ({region}):",
        "back_to_regions": "⬅️ Boşqa hudud",
        "ask_city_district": "<b>4/5-qadam.</b> {city}: tumanni tanlang. Agar mahallangiz ulardan birortasiga "
        "kirmasa, «Şaharning boşqa qismi» tugmasini bosing.",
        "other_city_part": "Şaharning boşqa qismi",
        "back": "⬅️ Orqaga",
        "ask_text": "<b>5/5-qadam.</b> Vaziyatni bitta xabarda yozing ({limit} belgigaça): "
        "nima sodir böldi, qayerda va qaçon, kimlar iştirok etdi.\n\n"
        "Rasm va hujjatlarni murojaat yuborilgandan keyin jönatişingiz mumkin.",
        "text_too_short": "Matn juda qisqa. Vaziyatni batafsilroq yozing.",
        "text_too_long": "Matn juda uzun: {length} ta belgi, ruxsat etilgani — {limit} tagaça. Uni qisqartiring — "
        "qöşimçalarni murojaat yuborilgandan keyin alohida xabarlarda jönatişingiz mumkin.",
        "text_only": "Iltimos, avval murojaatni matn körinişida yozing. "
        "Rasm va hujjatlarni murojaat yuborilgandan keyin jönatişingiz mumkin.",
        "summary": "📋 <b>Murojaat maʼlumotlarini tekşiring</b>\n\n"
        "👤 F. I. Ş.: {name}\n📞 Telefon: {phone}\n📍 Hudud: {region}\n\n"
        "📝 Murojaat matni:\n{text}\n\n<b>Hammasi töğrimi?</b>",
        "confirm_yes": "✅ Tasdiqlaş va yuboriş",
        "confirm_no": "✏️ Bekor qiliş va qayta töldiriş",
        "restarted": "Yaxşi, qaytadan töldiramiz.",
        "sent": "✅ №{number} arizangiz qabul qilindi va körib çiqilmoqda.\n\n"
        "Qöşimça maʼlumot (aniqlik, rasm, hujjat) bermoqçi bölsangiz, şu yerga yuboring — "
        "biz uni murojaatingizga qöşib beramiz.",
        "new_appeal": "📝 Yangi murojaat",
        "reply_header": "💬 №{number} murojaat böyiça javob:",
        "button_expired": "Bu tugma endi amal qilmaydi.",
        "use_buttons": "Iltimos, yuqoridagi tugmalar yordamida tanlang.",
        "start_hint": "Murojaat yuboriş uçun /start ni bosing",
        "your_id": "Sizning Telegram ID raqamingiz: <code>{id}</code>",
        "command_start": "Yangi murojaat",
        "taken": "🟡 №{number} murojaatingiz ijroga qabul qilindi. Javob şu çatga yuboriladi.",
        "closed": "✅ №{number} murojaatingiz körib çiqildi va yopildi. Agar sizda yangi savol paydo bölsa, "
        "/start buyruği orqali yangi murojaat yuboriş mumkin",
        "closed_followup": "№{number} murojaat yopilgan, u böyiça xabarlar endi qabul qilinmaydi. "
        "Yangi savolingiz bölsa, yangi murojaat yuboring: /start ni bosing.",
        "choose_appeal": "Sizda bir neçta oçiq murojaat bor. Bu xabar qaysi biriga tegişli?",
        "appeal_chosen": "📨 Xabar №{number} murojaatga yuborildi.",
    },
    "uz-cyrl": {
        "welcome": "Ассалому алайкум! Бу Жамғарманинг коррупция ҳолатлари ҳақида хабар бериш учун расмий боти.",
        "privacy": "🔒 Барча маълумотларингиз махфий сақланади ва учинчи шахсларга берилмайди.\n"
        "🤝 Илтимос, аниқ маълумотларни кўрсатинг, шунда биз сиз билан боғланиб, ёрдам бера оламиз.",
        "ask_name": "<b>1/5-қадам.</b> Фамилия, исм ва отангизнинг исмини киритинг:",
        "bad_name": "Илтимос, Ф. И. Ш.ни матн кўринишида киритинг (3 тадан 150 тагача белги).",
        "ask_phone": "<b>2/5-қадам.</b> Боғланиш учун телефон рақамингизни кўрсатинг: пастдаги "
        "«📱 Рақамимни юбориш» тугмасини босинг ёки рақамни киритинг, масалан: +998 90 123 45 67.",
        "share_phone": "📱 Рақамимни юбориш",
        "bad_phone": "Рақам аниқланмади. Уни +998 90 123 45 67 кўринишида киритинг "
        "ёки «📱 Рақамимни юбориш» тугмасини босинг.",
        "phone_saved": "✅ Рақам сақланди: {phone}",
        "ask_region": "<b>3/5-қадам.</b> Ҳудудингизни танланг:",
        "ask_district": "<b>4/5-қадам.</b> Туман ёки шаҳарни танланг ({region}):",
        "back_to_regions": "⬅️ Бошқа ҳудуд",
        "ask_city_district": "<b>4/5-қадам.</b> {city}: туманни танланг. Агар маҳаллангиз уларнинг бирортасига "
        "кирмаса, «Шаҳарнинг бошқа қисми» тугмасини босинг.",
        "other_city_part": "Шаҳарнинг бошқа қисми",
        "back": "⬅️ Орқага",
        "ask_text": "<b>5/5-қадам.</b> Вазиятни битта хабарда ёзинг ({limit} белгигача): "
        "нима содир бўлди, қаерда ва қачон, кимлар иштирок этди.\n\n"
        "Расм ва ҳужжатларни мурожаат юборилгандан кейин жўнатишингиз мумкин.",
        "text_too_short": "Матн жуда қисқа. Вазиятни батафсилроқ ёзинг.",
        "text_too_long": "Матн жуда узун: {length} та белги, рухсат этилгани — {limit} тагача. Уни қисқартиринг — "
        "қўшимчаларни мурожаат юборилгандан кейин алоҳида хабарларда жўнатишингиз мумкин.",
        "text_only": "Илтимос, аввал мурожаатни матн кўринишида ёзинг. "
        "Расм ва ҳужжатларни мурожаат юборилгандан кейин жўнатишингиз мумкин.",
        "summary": "📋 <b>Мурожаат маълумотларини текширинг</b>\n\n"
        "👤 Ф. И. Ш.: {name}\n📞 Телефон: {phone}\n📍 Ҳудуд: {region}\n\n"
        "📝 Мурожаат матни:\n{text}\n\n<b>Ҳаммаси тўғрими?</b>",
        "confirm_yes": "✅ Тасдиқлаш ва юбориш",
        "confirm_no": "✏️ Бекор қилиш ва қайта тўлдириш",
        "restarted": "Яхши, қайтадан тўлдирамиз.",
        "sent": "✅ №{number} аризангиз қабул қилинди ва кўриб чиқилмоқда.\n\n"
        "Қўшимча маълумот (аниқлик, расм, ҳужжат) бермоқчи бўлсангиз, шу ерга юборинг — "
        "биз уни мурожаатингизга қўшиб берамиз.",
        "new_appeal": "📝 Янги мурожаат",
        "reply_header": "💬 №{number} мурожаат бўйича жавоб:",
        "button_expired": "Бу тугма энди амал қилмайди.",
        "use_buttons": "Илтимос, юқоридаги тугмалар ёрдамида танланг.",
        "start_hint": "Мурожаат юбориш учун /start ни босинг",
        "your_id": "Сизнинг Telegram ID рақамингиз: <code>{id}</code>",
        "command_start": "Янги мурожаат",
        "taken": "🟡 №{number} мурожаатингиз ижрога қабул қилинди. Жавоб шу чатга юборилади.",
        "closed": "✅ №{number} мурожаатингиз кўриб чиқилди ва ёпилди. Агар сизда янги савол пайдо бўлса, "
        "/start буйруғи орқали янги мурожаат юбориш мумкин",
        "closed_followup": "№{number} мурожаат ёпилган, у бўйича хабарлар энди қабул қилинмайди. "
        "Янги саволингиз бўлса, янги мурожаат юборинг: /start ни босинг.",
        "choose_appeal": "Сизда бир нечта очиқ мурожаат бор. Бу хабар қайси бирига тегишли?",
        "appeal_chosen": "📨 Хабар №{number} мурожаатга юборилди.",
    },
    "en": {
        "welcome": "Hello! This is the Fund's official bot for reporting corruption.",
        "privacy": "🔒 All your data is confidential and is not shared with third parties.\n"
        "🤝 Please provide accurate details so that we can contact you and help.",
        "ask_name": "<b>Step 1 of 5.</b> Enter your full name (surname, first name, patronymic):",
        "bad_name": "Please enter your full name as text (3 to 150 characters).",
        "ask_phone": "<b>Step 2 of 5.</b> Provide a contact phone number: tap «📱 Share my number» below "
        "or type the number, e.g. +998 90 123 45 67.",
        "share_phone": "📱 Share my number",
        "bad_phone": "We could not recognise the number. Enter it as +998 90 123 45 67 or tap «📱 Share my number».",
        "phone_saved": "✅ Number saved: {phone}",
        "ask_region": "<b>Step 3 of 5.</b> Choose your region:",
        "ask_district": "<b>Step 4 of 5.</b> Choose your district or city ({region}):",
        "back_to_regions": "⬅️ Another region",
        "ask_city_district": "<b>Step 4 of 5.</b> {city}: choose your district. If your mahalla is in none of "
        "them, tap «Other part of the city».",
        "other_city_part": "Other part of the city",
        "back": "⬅️ Back",
        "ask_text": "<b>Step 5 of 5.</b> Describe the situation in one message (up to {limit} characters): "
        "what happened, where and when, who was involved.\n\n"
        "You can send photos and documents after submitting the report.",
        "text_too_short": "The text is too short. Please describe the situation in more detail.",
        "text_too_long": "The text is too long: {length} characters, the limit is {limit}. Please shorten it — "
        "you can send additions as separate messages after submitting the report.",
        "text_only": "Please describe your report in text first. "
        "You can send photos and documents after submitting it.",
        "summary": "📋 <b>Please check your report</b>\n\n"
        "👤 Full name: {name}\n📞 Phone: {phone}\n📍 Region: {region}\n\n"
        "📝 Report:\n{text}\n\n<b>Is everything correct?</b>",
        "confirm_yes": "✅ Confirm and send",
        "confirm_no": "✏️ Cancel and start over",
        "restarted": "OK, let's start over.",
        "sent": "✅ Your request No. {number} has been received and is being processed.\n\n"
        "If you want to add anything (details, photos, documents), just send it here — "
        "we will attach it to your report.",
        "new_appeal": "📝 New report",
        "reply_header": "💬 Reply to report No. {number}:",
        "button_expired": "This button is no longer active.",
        "use_buttons": "Please choose an option using the buttons above.",
        "start_hint": "To send a report, tap /start",
        "your_id": "Your Telegram ID: <code>{id}</code>",
        "command_start": "New report",
        "taken": "🟡 Your report No. {number} has been taken up. The reply will come to this chat.",
        "closed": "✅ Your report No. {number} has been reviewed and closed. If you have a new question, "
        "you can submit a new report with the /start command",
        "closed_followup": "Report No. {number} is closed and no longer accepts messages. "
        "If you have a new question, submit a new report: tap /start.",
        "choose_appeal": "You have several open reports. Which one is this message about?",
        "appeal_chosen": "📨 The message has been added to report No. {number}.",
    },
}

# Тексты для группы ответственных (всегда на русском). Персональные данные — только в карточке
# и названии темы внутри закрытой группы; в служебных уведомлениях их нет.
STATUS_ICONS = {"new": "🆕", "in_progress": "🟡", "closed": "✅"}
STATUS_LABELS = {"new": "Новое", "in_progress": "В работе", "closed": "Закрыто"}

REVIEW = {
    "topic_name": "{icon} Обращение №{number} | {name}",
    "card": "{icon} <b>Обращение №{number}</b> · {status}\n📅 {date}\n\n"
    "👤 <b>Ф. И. О.:</b> {name}\n📞 <b>Телефон:</b> {phone}\n💬 <b>Telegram:</b> {telegram}\n"
    "📍 <b>Регион:</b> {region}\n🌐 <b>Язык:</b> {language}\n\n"
    "📝 <b>Текст обращения:</b>\n{text}\n{details}\n"
    "ℹ️ <i>Всё, что ответственный напишет в этой теме, получит заявитель (от имени бота). "
    "Служебная заметка — начните сообщение с «!» или #comment: заявителю она не уходит. "
    "Сообщения заявителя бот копирует сюда.</i>",
    "card_taken": "\n🟡 <b>В работе:</b> {name}, с {date}\n",
    "card_closed": "\n✅ <b>Закрыто:</b> {name}, {date}\n",
    "btn_take": "🟡 Взять в работу",
    "btn_close": "✅ Закрыть обращение",
    "btn_close_confirm": "✅ Да, закрыть и уведомить заявителя",
    "btn_cancel": "↩️ Отмена",
    "btn_reopen": "🔄 Открыть снова",
    "confirm_close": "Подтвердите закрытие: заявитель получит уведомление.",
    "taken_answer": "Обращение взято в работу.",
    "already_taken": "Уже в работе: {name}.",
    "already_closed": "Обращение уже закрыто.",
    "already_open": "Обращение уже открыто.",
    "closed_answer": "Обращение закрыто, заявитель уведомлён.",
    "reopened_answer": "Обращение снова открыто.",
    "not_reviewer_button": "Нет прав: вы не указаны как ответственный по обращениям.",
    "button_expired": "Эта кнопка уже неактуальна.",
    "closed_note": "✅ Обращение №{number} закрыто ({name}). Заявитель уведомлён.",
    "reopened_note": "🔄 Обращение №{number} снова открыто ({name}).",
    "blocked": "⚠️ Не удалось доставить сообщение заявителю. Возможно, пользователь заблокировал бота. "
    "Свяжитесь по телефону из карточки обращения",
    "failed": "⚠️ Не удалось доставить сообщение заявителю: {error}",
    "gave_up": "⚠️ Сообщение не доставлено заявителю: Telegram был недоступен ({error}). Отправьте сообщение ещё раз.",
    "not_reviewer": "⛔ Сообщение не отправлено заявителю: вы не указаны как ответственный. "
    "Ваш Telegram ID: <code>{id}</code> — его можно добавить в настройках бота на сайте "
    "(«Настройки» → «Telegram-бот (антикоррупция)»). Служебную заметку можно оставить, начав сообщение с «!».",
    "anonymous": "⛔ Сообщение не отправлено: вы пишете анонимно от имени группы, и бот не может проверить, "
    "кто вы. Отключите «Анонимность» в своих правах администратора группы и отправьте сообщение ещё раз.",
    "appeal_closed": "🔒 Обращение №{number} закрыто — сообщение заявителю не отправлено. Чтобы продолжить "
    "переписку, нажмите «🔄 Открыть снова» в карточке обращения (закреплённое сообщение темы).",
    "album_sent": "⚠️ Пометка «!» пришла с опозданием: часть файлов этого альбома уже отправлена заявителю.",
    "copy_failed": "⚠️ Заявитель прислал сообщение ({kind}), но скопировать его в тему не удалось: {error}.",
    "copy_failed_text": "⚠️ Сообщение заявителя не удалось скопировать ({error}). Текст сообщения:\n\n{text}",
    "topic_recreated": "♻️ Прежняя тема обращения №{number} удалена или недоступна — создана эта. "
    "Предыдущая переписка сохранена в админке сайта.",
    "service_topic": "📋 Служебные уведомления",
    "service_new": "🆕 Обращение №{number} — {link}",
    "service_topic_failed": "⚠️ Не удалось создать тему для обращения №{number}: {error}. "
    "Бот повторит попытку автоматически; обращение сохранено и видно в админке сайта.",
    "service_undelivered": "⚠️ Сообщение заявителя по обращению №{number} не передано в группу: {error}. "
    "Оно сохранено в админке сайта.",
    "group_id": "ℹ️ <b>Настройка группы</b>\n"
    "ID этой группы: <code>{chat_id}</code>\n"
    "Темы (Topics): {forum}\n"
    "Бот — администратор: {admin}\n"
    "Право «Управление темами»: {topics}\n"
    "Право «Закрепление сообщений»: {pin}\n"
    "Группа подключена к боту: {connected}\n\n"
    "Ваш Telegram ID: <code>{user_id}</code>",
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


def location_name(region: str, district: str, lang: str) -> str:
    """«Самаркандская область, Иштыханский район»; без района — только регион."""
    name = region_name(region, lang)
    return f"{name}, {district_name(region, district, lang)}" if district else name


def language_label(code: str) -> str:
    return dict(LANGUAGES).get(code, code)
