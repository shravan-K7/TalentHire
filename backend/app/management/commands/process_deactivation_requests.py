from django.core.management.base import BaseCommand

from app.services.deactivation_service import process_due_deactivations


class Command(BaseCommand):
    help = "Auto-delete accounts whose pending deactivation requests have passed their 7-day deadline."

    def handle(self, *args, **options):
        count = process_due_deactivations()
        self.stdout.write(self.style.SUCCESS(f"Processed {count} due account deactivation request(s)."))
