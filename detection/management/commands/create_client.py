from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = 'Создать клиента ЛК: логин и пароль выдаются после оплаты. Регистрации нет'

    def add_arguments(self, parser):
        parser.add_argument('--username', required=True)
        parser.add_argument('--password', required=True)
        parser.add_argument('--reset', action='store_true',
                            help='Сменить пароль существующего клиента')

    def handle(self, *args, **opts):
        User = get_user_model()
        user, created = User.objects.get_or_create(
            username=opts['username'],
            defaults={'is_staff': False, 'is_superuser': False},
        )
        if not created and not opts['reset']:
            raise CommandError('Клиент уже существует. Для смены пароля добавь --reset')
        user.set_password(opts['password'])
        user.is_active = True
        user.save()
        self.stdout.write(self.style.SUCCESS('Клиент %s готов к входу' % user.username))