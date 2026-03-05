from django.core.management.base import BaseCommand
from apps.core.tasks import ingest_customer_data, ingest_loan_data


class Command(BaseCommand):
    help = 'Ingest initial customer and loan data using Celery background workers'

    def handle(self, *args, **options):
        self.stdout.write('Dispatching data ingestion tasks to Celery workers...')

        # customer data must be ingested first, then loan data
        result = ingest_customer_data.apply_async(
            link=ingest_loan_data.si()
        )

        self.stdout.write(self.style.SUCCESS(
            f'Data ingestion tasks dispatched. Task ID: {result.id}'
        ))
