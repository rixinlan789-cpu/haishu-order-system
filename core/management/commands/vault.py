from django.core.management.base import BaseCommand
from core.operations import make_backup, restore, now


class Command(BaseCommand):
    def add_arguments(self, p):
        p.add_argument("--restore")

    def handle(self, *args, **opts):
        if opts["restore"]:
            restore(opts["restore"])
            self.stdout.write("Restored into empty database")
        else:
            self.stdout.write(
                str(make_backup("manual-" + now().strftime("%Y%m%d-%H%M%S")))
            )
