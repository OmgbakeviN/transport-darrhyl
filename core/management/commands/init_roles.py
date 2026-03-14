from django.core.management.base import BaseCommand
from django.contrib.auth.models import Group

ROLE_NAMES = ["PASSENGER", "CONTROLLER", "OPERATOR"]


class Command(BaseCommand):
    def handle(self, *args, **options):
        for name in ROLE_NAMES:
            Group.objects.get_or_create(name=name)
        self.stdout.write(self.style.SUCCESS("Roles created/verified: " + ", ".join(ROLE_NAMES)))
