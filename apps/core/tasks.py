import os
from datetime import datetime
from celery import shared_task
from django.conf import settings


@shared_task(name='ingest_customer_data')
def ingest_customer_data():
    from openpyxl import load_workbook
    from apps.core.models import Customer

    file_path = os.path.join(settings.DATA_DIR, 'customer_data.xlsx')
    wb = load_workbook(file_path)
    ws = wb.active

    customers = []
    for row in ws.iter_rows(min_row=2, values_only=True):
        customer_id, first_name, last_name, age, phone_number, monthly_salary, approved_limit = row
        if customer_id is None:
            continue
        customers.append(Customer(
            id=customer_id,
            first_name=first_name,
            last_name=last_name,
            age=age,
            phone_number=phone_number,
            monthly_salary=monthly_salary,
            approved_limit=approved_limit,
        ))

    Customer.objects.bulk_create(customers, ignore_conflicts=True)
    return f"Ingested {len(customers)} customers."


@shared_task(name='ingest_loan_data')
def ingest_loan_data():
    from openpyxl import load_workbook
    from apps.core.models import Loan, Customer

    file_path = os.path.join(settings.DATA_DIR, 'loan_data.xlsx')
    wb = load_workbook(file_path)
    ws = wb.active

    existing_customer_ids = set(Customer.objects.values_list('id', flat=True))

    loans = []
    for row in ws.iter_rows(min_row=2, values_only=True):
        customer_id, loan_id, loan_amount, tenure, interest_rate, monthly_payment, emis_paid_on_time, date_of_approval, end_date = row

        if customer_id is None:
            continue

        if customer_id not in existing_customer_ids:
            continue

        start_date = date_of_approval.date() if isinstance(date_of_approval, datetime) else date_of_approval
        end_dt = end_date.date() if isinstance(end_date, datetime) else end_date

        loans.append(Loan(
            id=loan_id,
            customer_id=customer_id,
            loan_amount=loan_amount,
            tenure=tenure,
            interest_rate=interest_rate,
            monthly_repayment=monthly_payment,
            emis_paid_on_time=emis_paid_on_time,
            start_date=start_date,
            end_date=end_dt,
        ))

    Loan.objects.bulk_create(loans, ignore_conflicts=True)
    return f"Ingested {len(loans)} loans."
