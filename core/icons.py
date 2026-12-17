"""Набор иконок сайта (static/img/icons.svg). Ключ — id символа в спрайте."""

ICON_CHOICES = [
    ("info", "Информация"),
    ("building", "Учреждение"),
    ("briefcase", "Деятельность"),
    ("hand", "Услуги, помощь"),
    ("coins", "Деньги, ссуда"),
    ("percent", "Субсидия"),
    ("gift", "Грант"),
    ("document", "Документы"),
    ("chart", "Показатели"),
    ("laptop", "Электронные услуги"),
    ("megaphone", "Пресс-центр"),
    ("calendar", "Календарь"),
    ("users", "Сотрудники"),
    ("phone", "Контакты"),
    ("shield", "Противодействие коррупции"),
    ("globe", "Внешний сайт"),
    ("video", "Видео"),
]
ICON_KEYS = {key for key, _label in ICON_CHOICES}
