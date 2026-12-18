"""Районы и города областного (республиканского) подчинения — шаг «Район или город» в боте.

Состав: Национальный комитет по статистике (SIAT, показатель 2.01.01.0036 «Районы»,
обновлён 12.06.2026: 177 районов). Узбекские названия — по действующим актам Президента
(ПП-49 и ПП-48 от 05.02.2026 и др.), русские и английские — по SIAT; сверено с порталами
хокимиятов (gov.uz). Источники и спорные написания — в docs/ADMINISTRATIVE_DIVISIONS.md.

Включены: все районы (в том числе 12 районов Ташкента и 2 района в городе Наманган)
и города областного или республиканского подчинения (31). Не включены: города районного
подчинения, городские посёлки, кишлаки и махалли.

Код пункта — постоянный ключ, он хранится в обращениях: при переименовании района код
не меняют. Махалли позже добавятся третьим уровнем с ключом «код региона + код района».
"""

from functools import lru_cache

from core.uzlatin import to_new_latin

DISTRICT = "d"
CITY = "c"

# Одна строка — один пункт: код | тип (d — район, c — город, d>код_города — район в составе
# города: показывается после выбора этого города) | русское название (для района —
# прилагательное без слова «район») | узбекское латиницей в прежнем написании (буквы Ö Ğ Ş Ç
# подставляются автоматически) | узбекское кириллицей | английское.
_RAW = {
    "karakalpakstan": """
        amudaryo | d | Амударьинский | Amudaryo | Амударё | Amudarya
        beruniy | d | Берунийский | Beruniy | Беруний | Beruniy
        bozatov | d | Бозатауский | Boʻzatov | Бўзатов | Bozatau
        chimboy | d | Чимбайский | Chimboy | Чимбой | Chimbay
        ellikqala | d | Элликкалинский | Ellikqalʼa | Элликқалъа | Ellikkala
        kegeyli | d | Кегейлийский | Kegeyli | Кегейли | Kegeyli
        moynoq | d | Муйнакский | Moʻynoq | Мўйноқ | Muynak
        nukus | d | Нукусский | Nukus | Нукус | Nukus
        qonlikol | d | Канлыкульский | Qonlikoʻl | Қонликўл | Kanlykul
        qongirot | d | Кунградский | Qoʻngʻirot | Қўнғирот | Kungrad
        qoraozak | d | Караузякский | Qoraoʻzak | Қораўзак | Karauzak
        shumanay | d | Шуманайский | Shumanay | Шуманай | Shumanai
        taxiatosh | d | Тахиаташский | Taxiatosh | Тахиатош | Takhiatash
        taxtakopir | d | Тахтакупырский | Taxtakoʻpir | Тахтакўпир | Takhtakupyr
        tortkol | d | Турткульский | Toʻrtkoʻl | Тўрткўл | Turtkul
        xojayli | d | Ходжейлийский | Xoʻjayli | Хўжайли | Khojeyli
        nukus_city | c | Нукус | Nukus | Нукус | Nukus
    """,
    "andijan": """
        andijon | d | Андижанский | Andijon | Андижон | Andijan
        asaka | d | Асакинский | Asaka | Асака | Asaka
        baliqchi | d | Балыкчинский | Baliqchi | Балиқчи | Balykchi
        boston | d | Бустонский | Boʻston | Бўстон | Bustan
        buloqboshi | d | Булакбашинский | Buloqboshi | Булоқбоши | Bulakbashi
        izboskan | d | Избасканский | Izboskan | Избоскан | Izbaskan
        jalaquduq | d | Жалакудукский | Jalaquduq | Жалақудуқ | Jalaquduk
        marhamat | d | Мархаматский | Marhamat | Марҳамат | Markhamat
        oltinkol | d | Алтынкульский | Oltinkoʻl | Олтинкўл | Altynkul
        paxtaobod | d | Пахтаабадский | Paxtaobod | Пахтаобод | Pakhtaabad
        qorgontepa | d | Кургантепинский | Qoʻrgʻontepa | Қўрғонтепа | Kurgantepa
        shahrixon | d | Шахриханский | Shahrixon | Шаҳрихон | Shakhrikhan
        ulugnor | d | Улугнорский | Ulugʻnor | Улуғнор | Ulugnor
        xojaobod | d | Ходжаабадский | Xoʻjaobod | Хўжаобод | Khojaabad
        andijon_city | c | Андижан | Andijon | Андижон | Andijan
        xonobod_city | c | Ханабад | Xonobod | Хонобод | Khanabad
    """,
    "bukhara": """
        buxoro | d | Бухарский | Buxoro | Бухоро | Bukhara
        gijduvon | d | Гиждуванский | Gʻijduvon | Ғиждувон | Gijduvan
        jondor | d | Жондорский | Jondor | Жондор | Jondor
        kogon | d | Каганский | Kogon | Когон | Kagan
        olot | d | Алатский | Olot | Олот | Alat
        peshku | d | Пешкунский | Peshku | Пешку | Peshkun
        qorakol | d | Каракульский | Qorakoʻl | Қоракўл | Karakul
        qorovulbozor | d | Караулбазарский | Qorovulbozor | Қоровулбозор | Qorovulbozor
        romitan | d | Ромитанский | Romitan | Ромитан | Romitan
        shofirkon | d | Шафирканский | Shofirkon | Шофиркон | Shafirkan
        vobkent | d | Вабкентский | Vobkent | Вобкент | Vobkent
        buxoro_city | c | Бухара | Buxoro | Бухоро | Bukhara
        kogon_city | c | Каган | Kogon | Когон | Kagan
    """,
    "jizzakh": """
        arnasoy | d | Арнасайский | Arnasoy | Арнасой | Arnasay
        baxmal | d | Бахмальский | Baxmal | Бахмал | Bakhmal
        dostlik | d | Дустликский | Doʻstlik | Дўстлик | Dustlik
        forish | d | Фаришский | Forish | Фориш | Farish
        gallaorol | d | Галляаральский | Gʻallaorol | Ғаллаорол | Gallaaral
        mirzachol | d | Мирзачульский | Mirzachoʻl | Мирзачўл | Mirzachul
        paxtakor | d | Пахтакорский | Paxtakor | Пахтакор | Pakhtakor
        sharof_rashidov | d | Шароф-Рашидовский | Sharof Rashidov | Шароф Рашидов | Sharof Rashidov
        yangiobod | d | Янгиободский | Yangiobod | Янгиобод | Yangiabad
        zafarobod | d | Зафарабадский | Zafarobod | Зафаробод | Zafarabad
        zarbdor | d | Зарбдарский | Zarbdor | Зарбдор | Zarbdar
        zomin | d | Зааминский | Zomin | Зомин | Zomin
        jizzax_city | c | Джизак | Jizzax | Жиззах | Jizzakh
    """,
    "kashkadarya": """
        chiroqchi | d | Чиракчинский | Chiroqchi | Чироқчи | Chirakchi
        dehqonobod | d | Дехканабадский | Dehqonobod | Деҳқонобод | Dehkanabad
        guzor | d | Гузарский | Gʻuzor | Ғузор | Guzor
        kasbi | d | Касбинский | Kasbi | Касби | Kasbi
        kitob | d | Китабский | Kitob | Китоб | Kitab
        kokdala | d | Кукдалинский | Koʻkdala | Кўкдала | Kukdala
        koson | d | Касанский | Koson | Косон | Kasan
        mirishkor | d | Миришкорский | Mirishkor | Миришкор | Mirishkor
        muborak | d | Мубарекский | Muborak | Муборак | Mubarek
        nishon | d | Нишанский | Nishon | Нишон | Nishon
        qamashi | d | Камашинский | Qamashi | Қамаши | Kamashi
        qarshi | d | Каршинский | Qarshi | Қарши | Karshi
        shahrisabz | d | Шахрисабзский | Shahrisabz | Шаҳрисабз | Shakhrisabz
        yakkabog | d | Яккабагский | Yakkabogʻ | Яккабоғ | Yakkabag
        qarshi_city | c | Карши | Qarshi | Қарши | Karshi
        shahrisabz_city | c | Шахрисабз | Shahrisabz | Шаҳрисабз | Shakhrisabz
    """,
    "navoi": """
        karmana | d | Карманинский | Karmana | Кармана | Karmana
        konimex | d | Канимехский | Konimex | Конимех | Kanimekh
        navbahor | d | Навбахорский | Navbahor | Навбаҳор | Navbahor
        nurota | d | Нуратинский | Nurota | Нурота | Nurota
        qiziltepa | d | Кызылтепинский | Qiziltepa | Қизилтепа | Kyzyltepa
        tomdi | d | Тамдынский | Tomdi | Томди | Tomdy
        uchquduq | d | Учкудукский | Uchquduq | Учқудуқ | Uchkuduk
        xatirchi | d | Хатырчинский | Xatirchi | Хатирчи | Khatyrchi
        gozgon_city | c | Газган | Gʻozgʻon | Ғозғон | Gazgan
        navoiy_city | c | Навои | Navoiy | Навоий | Navoi
        zarafshon_city | c | Зарафшан | Zarafshon | Зарафшон | Zarafshan
    """,
    "namangan": """
        chortoq | d | Чартакский | Chortoq | Чортоқ | Chartak
        chust | d | Чустский | Chust | Чуст | Chust
        davlatobod | d>namangan_city | Давлатабадский | Davlatobod | Давлатобод | Davlatabad
        kosonsoy | d | Касансайский | Kosonsoy | Косонсой | Kasansay
        mingbuloq | d | Мингбулакский | Mingbuloq | Мингбулоқ | Mingbulak
        namangan | d | Наманганский | Namangan | Наманган | Namangan
        norin | d | Нарынский | Norin | Норин | Naryn
        pop | d | Папский | Pop | Поп | Pop
        toraqorgon | d | Туракурганский | Toʻraqoʻrgʻon | Тўрақўрғон | Turakurgan
        uchqorgon | d | Учкурганский | Uchqoʻrgʻon | Учқўрғон | Uchkurgan
        uychi | d | Уйчинский | Uychi | Уйчи | Uychi
        yangi_namangan | d>namangan_city | Янги Наманганский | Yangi Namangan | Янги Наманган | Yangi Namangan
        yangiqorgon | d | Янгикурганский | Yangiqoʻrgʻon | Янгиқўрғон | Yangikurgan
        namangan_city | c | Наманган | Namangan | Наманган | Namangan
    """,
    "samarkand": """
        bulungur | d | Булунгурский | Bulungʻur | Булунғур | Bulungur
        ishtixon | d | Иштыханский | Ishtixon | Иштихон | Ishtykhan
        jomboy | d | Джамбайский | Jomboy | Жомбой | Jomboy
        kattaqorgon | d | Каттакурганский | Kattaqoʻrgʻon | Каттақўрғон | Kattakurgan
        narpay | d | Нарпайский | Narpay | Нарпай | Narpai
        nurobod | d | Нурабадский | Nurobod | Нуробод | Nurabad
        oqdaryo | d | Акдарьинский | Oqdaryo | Оқдарё | Akdarya
        pastdargom | d | Пастдаргомский | Pastdargʻom | Пастдарғом | Pastdargom
        paxtachi | d | Пахтачийский | Paxtachi | Пахтачи | Pakhtachi
        payariq | d | Пайарыкский | Payariq | Паяриқ | Payaryk
        qoshrabot | d | Кошрабадский | Qoʻshrabot | Қўшработ | Koshrabad
        samarqand | d | Самаркандский | Samarqand | Самарқанд | Samarkand
        toyloq | d | Тайлякский | Toyloq | Тойлоқ | Tailak
        urgut | d | Ургутский | Urgut | Ургут | Urgut
        kattaqorgon_city | c | Каттакурган | Kattaqoʻrgʻon | Каттақўрғон | Kattaqo'rg'on
        samarqand_city | c | Самарканд | Samarqand | Самарқанд | Samarkand
    """,
    "surkhandarya": """
        angor | d | Ангорский | Angor | Ангор | Angor
        bandixon | d | Бандихонский | Bandixon | Бандихон | Bandykhan
        boysun | d | Байсунский | Boysun | Бойсун | Baysun
        denov | d | Денауский | Denov | Денов | Denau
        jarqorgon | d | Джаркурганский | Jarqoʻrgʻon | Жарқўрғон | Jarkurgan
        muzrabot | d | Музрабадский | Muzrabot | Музработ | Muzrabad
        oltinsoy | d | Алтынсайский | Oltinsoy | Олтинсой | Altynsay
        qiziriq | d | Кизирикский | Qiziriq | Қизириқ | Kizirik
        qumqorgon | d | Кумкурганский | Qumqoʻrgʻon | Қумқўрғон | Kumkurgan
        sariosiyo | d | Сариасийский | Sariosiyo | Сариосиё | Sariosia
        sherobod | d | Шерабадский | Sherobod | Шеробод | Sherabad
        shorchi | d | Шурчинский | Shoʻrchi | Шўрчи | Shurchi
        termiz | d | Термезский | Termiz | Термиз | Termiz
        uzun | d | Узунский | Uzun | Узун | Uzun
        termiz_city | c | Термез | Termiz | Термиз | Termiz
    """,
    "syrdarya": """
        boyovut | d | Баяутский | Boyovut | Боёвут | Bayaut
        guliston | d | Гулистанский | Guliston | Гулистон | Gulistan
        mirzaobod | d | Мирзаабадский | Mirzaobod | Мирзаобод | Mirzaabad
        oqoltin | d | Акалтынский | Oqoltin | Оқолтин | Akaltyn
        sardoba | d | Сардобский | Sardoba | Сардоба | Sardoba
        sayxunobod | d | Сайхунабадский | Sayxunobod | Сайхунобод | Saykhunabad
        sirdaryo | d | Сырдарьинский | Sirdaryo | Сирдарё | Syrdarya
        xovos | d | Хавасский | Xovos | Ховос | Khovos
        guliston_city | c | Гулистан | Guliston | Гулистон | Gulistan
        shirin_city | c | Ширин | Shirin | Ширин | Shirin
        yangiyer_city | c | Янгиер | Yangiyer | Янгийер | Yangier
    """,
    "tashkent_region": """
        bekobod | d | Бекабадский | Bekobod | Бекобод | Bekabad
        boka | d | Букинский | Boʻka | Бўка | Buka
        bostonliq | d | Бостанлыкский | Boʻstonliq | Бўстонлиқ | Bostanlyk
        chinoz | d | Чиназский | Chinoz | Чиноз | Chinaz
        ohangaron | d | Ахангаранский | Ohangaron | Оҳангарон | Akhangaran
        oqqorgon | d | Аккурганский | Oqqoʻrgʻon | Оққўрғон | Akkurgan
        ortachirchiq | d | Уртачирчикский | Oʻrta Chirchiq | Ўрта Чирчиқ | Urtachirchik
        parkent | d | Паркентский | Parkent | Паркент | Parkent
        piskent | d | Пскентский | Piskent | Пискент | Piskent
        qibray | d | Кибрайский | Qibray | Қибрай | Kibray
        quyichirchiq | d | Куйичирчикский | Quyi Chirchiq | Қуйи Чирчиқ | Kuyichirchik
        toshkent | d | Ташкентский | Toshkent | Тошкент | Tashkent
        yangiyol | d | Янгиюльский | Yangiyoʻl | Янгийўл | Yangiyul
        yuqorichirchiq | d | Юкоричирчикский | Yuqori Chirchiq | Юқори Чирчиқ | Yukorichirchik
        zangiota | d | Зангиатинский | Zangiota | Зангиота | Zangiata
        angren_city | c | Ангрен | Angren | Ангрен | Angren
        bekobod_city | c | Бекабад | Bekobod | Бекобод | Bekabad
        chirchiq_city | c | Чирчик | Chirchiq | Чирчиқ | Chirchik
        nurafshon_city | c | Нурафшон | Nurafshon | Нурафшон | Nurafshan
        ohangaron_city | c | Ахангаран | Ohangaron | Оҳангарон | Akhangaran
        olmaliq_city | c | Алмалык | Olmaliq | Олмалиқ | Almalyk
        yangiyol_city | c | Янгиюль | Yangiyoʻl | Янгийўл | Yangiyul
    """,
    "fergana": """
        bagdod | d | Багдадский | Bagʻdod | Бағдод | Baghdad
        beshariq | d | Бешарыкский | Beshariq | Бешариқ | Besharik
        buvayda | d | Бувайдинский | Buvayda | Бувайда | Buvayda
        dangara | d | Дангаринский | Dangʻara | Данғара | Dangara
        fargona | d | Ферганский | Fargʻona | Фарғона | Fergana
        furqat | d | Фуркатский | Furqat | Фурқат | Furkat
        oltiariq | d | Алтыарыкский | Oltiariq | Олтиариқ | Altyaryk
        ozbekiston | d | Узбекистанский | Oʻzbekiston | Ўзбекистон | Uzbekistan
        qoshtepa | d | Куштепинский | Qoʻshtepa | Қўштепа | Kushtepa
        quva | d | Кувинский | Quva | Қува | Kuva
        rishton | d | Риштанский | Rishton | Риштон | Rishtan
        sox | d | Сохский | Soʻx | Сўх | Sokh
        toshloq | d | Ташлакский | Toshloq | Тошлоқ | Tashlak
        uchkoprik | d | Учкуприкский | Uchkoʻprik | Учкўприк | Uchkuprik
        yozyovon | d | Язъяванский | Yozyovon | Ёзёвон | Yazyavan
        fargona_city | c | Фергана | Fargʻona | Фарғона | Fergana
        margilon_city | c | Маргилан | Margʻilon | Марғилон | Margilan
        qoqon_city | c | Коканд | Qoʻqon | Қўқон | Kokand
        quvasoy_city | c | Кувасай | Quvasoy | Қувасой | Kuvasay
    """,
    "khorezm": """
        bogot | d | Багатский | Bogʻot | Боғот | Bagat
        gurlan | d | Гурленский | Gurlan | Гурлан | Gurlan
        qoshkopir | d | Кошкупырский | Qoʻshkoʻpir | Қўшкўпир | Kushkupyr
        shovot | d | Шаватский | Shovot | Шовот | Shavat
        tuproqqala | d | Тупроккалинский | Tuproqqalʼa | Тупроққалъа | Tuprakkala
        urganch | d | Ургенчский | Urganch | Урганч | Urgench
        hazorasp | d | Хазараспский | Hazorasp | Ҳазорасп | Khazarasp
        xiva | d | Хивинский | Xiva | Хива | Khiva
        xonqa | d | Ханкинский | Xonqa | Хонқа | Khanka
        yangiariq | d | Янгиарыкский | Yangiariq | Янгиариқ | Yangiaryk
        yangibozor | d | Янгибазарский | Yangibozor | Янгибозор | Yangibazar
        urganch_city | c | Ургенч | Urganch | Урганч | Urgench
        xiva_city | c | Хива | Xiva | Хива | Khiva
    """,
    "tashkent_city": """
        bektemir | d | Бектемирский | Bektemir | Бектемир | Bektemir
        chilonzor | d | Чиланзарский | Chilonzor | Чилонзор | Chilanzar
        mirobod | d | Мирабадский | Mirobod | Миробод | Mirabad
        mirzo_ulugbek | d | Мирзо Улугбекский | Mirzo Ulugʻbek | Мирзо Улуғбек | Mirzo Ulugbek
        olmazor | d | Алмазарский | Olmazor | Олмазор | Almazar
        sergeli | d | Сергелийский | Sergeli | Сергели | Sergeli
        shayxontohur | d | Шайхантахурский | Shayxontohur | Шайхонтоҳур | Shaykhantakhur
        uchtepa | d | Учтепинский | Uchtepa | Учтепа | Uchtepa
        yakkasaroy | d | Яккасарайский | Yakkasaroy | Яккасарой | Yakkasaray
        yangihayot | d | Янгихаётский | Yangihayot | Янгиҳаёт | Yangikhayot
        yashnobod | d | Яшнободский | Yashnobod | Яшнобод | Yashnabad
        yunusobod | d | Юнусабадский | Yunusobod | Юнусобод | Yunusabad
    """,
}


def _parse(raw: str) -> list[tuple[str, str, str, str, str, str]]:
    rows = []
    for line in raw.strip().splitlines():
        code, kind, ru, latin, cyrillic, english = (part.strip() for part in line.split("|"))
        rows.append((code, kind, ru, latin, cyrillic, english))
    return rows


# {регион: [(код, тип, ru, латиница, кириллица, en)]}; тип района в составе города — "d>код_города".
DATA = {region: _parse(raw) for region, raw in _RAW.items()}


def _names(kind: str, ru: str, latin: str, cyrillic: str, english: str) -> dict[str, tuple[str, str]]:
    """{язык: (надпись на кнопке, полное название)}."""
    new_latin = to_new_latin(latin)
    if kind == CITY:
        return {
            "ru": (f"г. {ru}", f"город {ru}"),
            "uz-latn": (f"{new_latin} şahri", f"{new_latin} şahri"),
            "uz-cyrl": (f"{cyrillic} шаҳри", f"{cyrillic} шаҳри"),
            "en": (f"{english} city", f"{english} city"),
        }
    return {
        "ru": (ru, f"{ru} район"),
        "uz-latn": (new_latin, f"{new_latin} tumani"),
        "uz-cyrl": (cyrillic, f"{cyrillic} тумани"),
        "en": (english, f"{english} district"),
    }


@lru_cache(maxsize=1)
def _index() -> dict[str, list[tuple[str, str, str, dict, dict]]]:
    """{регион: [(код, тип, код города или "", названия, названия без города)]}."""
    index = {}
    for region, rows in DATA.items():
        city_names = {code: _names(CITY, ru, lat, cyr, en) for code, kind, ru, lat, cyr, en in rows if kind == CITY}
        items = []
        for code, kind, ru, lat, cyr, en in rows:
            kind, _sep, parent = kind.partition(">")
            names = _names(kind, ru, lat, cyr, en)
            full = names
            if parent:  # «Давлатабадский район (г. Наманган)»
                city = city_names[parent]
                short = {"ru": city["ru"][0], "uz-latn": city["uz-latn"][1], "uz-cyrl": city["uz-cyrl"][1]}
                short["en"] = city["en"][1]
                full = {lang: (button, f"{name} ({short[lang]})") for lang, (button, name) in names.items()}
            items.append((code, kind, parent, full, names))
        index[region] = items
    return index


def districts(region: str) -> list[tuple[str, str, dict]]:
    """[(код, тип, названия по языкам)] для региона — все районы и города; пусто, если их нет."""
    return [(code, kind, names) for code, kind, _parent, names, _short in _index().get(region, [])]


def district_codes(region: str) -> list[str]:
    return [code for code, _kind, _names in districts(region)]


def district_name(region: str, code: str, lang: str) -> str:
    for item_code, _kind, names in districts(region):
        if item_code == code:
            return names.get(lang, names["ru"])[1]
    return code or ""


def city_districts(region: str, city: str) -> list[str]:
    """Коды районов в составе города (Наманган: Давлатабадский, Янги Наманганский)."""
    return [code for code, _kind, parent, _names, _short in _index().get(region, []) if parent == city]


def top_level_codes(region: str) -> list[str]:
    """Пункты первого списка: города и районы, кроме районов в составе города."""
    return [code for code, _kind, parent, _names, _short in _index().get(region, []) if not parent]


# Порядок букв, которых нет в конце Юникода в нужном месте: Ё — сразу после Е;
# узбекские Ў Қ Ғ Ҳ и Ö Ğ Ş Ç — после остальных, в порядке узбекского алфавита.
_ORDER = str.maketrans(
    {
        "Ё": "Е\U0010ffff",
        "ё": "е\U0010ffff",
        "Ў": "Я\U0010fff0",
        "ў": "я\U0010fff0",
        "Ғ": "Қ\U0010ffff",
        "ғ": "қ\U0010ffff",
        "Ç": "Ş\U0010ffff",
        "ç": "ş\U0010ffff",
    }
)


def _sort_key(item: tuple[str, str]) -> str:
    return item[0].translate(_ORDER)


def district_rows(region: str, lang: str) -> list[list[tuple[str, str]]]:
    """Ряды кнопок: города — каждый во всю ширину, районы — по два в ряд, по алфавиту языка."""
    items = [item for item in _index().get(region, []) if not item[2]]
    cities = sorted(((n[lang][0], code) for code, kind, _p, n, _s in items if kind == CITY), key=_sort_key)
    areas = sorted(((n[lang][0], code) for code, kind, _p, n, _s in items if kind == DISTRICT), key=_sort_key)
    rows = [[city] for city in cities]
    rows += [areas[i : i + 2] for i in range(0, len(areas), 2)]
    return rows


def city_district_rows(region: str, city: str, lang: str) -> list[list[tuple[str, str]]]:
    """Районы в составе города — по одному в ряд, полным названием без города («Давлатабадский район»)."""
    items = [(short[lang][1], code) for code, _k, parent, _n, short in _index().get(region, []) if parent == city]
    return [[item] for item in sorted(items, key=_sort_key)]
