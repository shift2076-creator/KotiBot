from django.core.management.base import BaseCommand, CommandError
from urllib.parse import quote

from portal.models import User
from portal.services import ADAPTERS


class Command(BaseCommand):
    help = ('Delete one Vaultwarden account that matches no portal user. Its vault contents are lost for good. '
            'Run without --confirm to see what would be deleted.')

    def add_arguments(self, parser):
        parser.add_argument('email')
        parser.add_argument('--confirm', default='', help='Repeat the email exactly to delete.')

    def handle(self, *args, **options):
        email = options['email'].strip()
        adapter = ADAPTERS.get('passwords')
        if adapter is None:
            raise CommandError('Password Manager is not configured.')
        if User.objects.filter(email__iexact=email).exists():
            raise CommandError('That email belongs to a portal user. Remove the portal user first; nothing was deleted.')
        admin = adapter.client.admin(adapter.admin_token)
        rows = admin.request('GET', '/admin/users')
        found = [row for row in rows if isinstance(row, dict) and str(row.get('email', '')).casefold() == email.casefold()]
        if len(found) != 1 or not isinstance(found[0].get('id'), str):
            raise CommandError('No single Vaultwarden account has that email. Nothing was deleted.')
        if options['confirm'] != email:
            self.stdout.write('Would delete the Vaultwarden account ' + email + '. Run again with --confirm ' + email)
            return
        admin.request('POST', '/admin/users/' + quote(found[0]['id'], safe='') + '/delete', {})
        self.stdout.write('Deleted the Vaultwarden account ' + email)
