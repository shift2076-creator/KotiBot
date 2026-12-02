import json

from django.core.management.base import BaseCommand

from portal.models import User


class Command(BaseCommand):
    help = (
        'Print the portal accounts as JSON for KotiBot\'s Import portal accounts window. '
        'The output holds password hashes: pipe it straight to where it is needed and do not save it.'
    )

    def handle(self, *args, **options):
        rows = [
            {
                'email': user.email,
                'display_name': user.display_name,
                'role': user.role,
                'is_active': user.is_active,
                'password_hash': user.password,
                'service_access': user.service_access,
                'vault_user_id': user.vault_user_id,
            }
            for user in User.objects.order_by('email')
        ]
        self.stdout.write(json.dumps({'accounts': rows}))
