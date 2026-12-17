import signal
import sys

from django.core.management.base import BaseCommand

from antikor.runner import BotRunner


class Command(BaseCommand):
    help = "Запускает антикоррупционного Telegram-бота. Токен задаётся в админке: Настройки → Telegram-бот."

    def handle(self, *args, **options):
        runner = BotRunner()

        def stop(signum, frame):
            if runner.stop_event.is_set():
                sys.exit(1)  # повторное Ctrl+C — выйти сразу
            self.stdout.write("Останавливаю бота (до 15 секунд)… Повторное Ctrl+C — выйти немедленно.")
            runner.stop()

        signal.signal(signal.SIGINT, stop)
        signal.signal(signal.SIGTERM, stop)
        self.stdout.write("Бот запускается. Остановить: Ctrl+C.")
        runner.run()
        self.stdout.write("Бот остановлен.")
