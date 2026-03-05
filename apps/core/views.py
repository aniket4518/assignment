import math
from datetime import date

from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .models import Customer, Loan
from .serializers import (
    CustomerRegistrationSerializer,
    CustomerRegistrationResponseSerializer,
    CheckEligibilityRequestSerializer,
    CheckEligibilityResponseSerializer,
    CreateLoanRequestSerializer,
    CreateLoanResponseSerializer,
    ViewLoanSerializer,
    ViewLoansListSerializer,
    LoanCustomerSerializer,
)


def calculate_credit_score(customer):
    # returns a score from 0 to 100 based on past loan history
    loans = Loan.objects.filter(customer=customer)

    if not loans.exists():
        return 50

    total_loans = loans.count()
    current_year = date.today().year
    current_year_loans = loans.filter(start_date__year=current_year).count()

    total_emis = 0
    on_time_emis = 0
    total_loan_volume = 0
    current_loan_sum = 0

    for loan in loans:
        total_emis += loan.tenure
        on_time_emis += loan.emis_paid_on_time
        total_loan_volume += loan.loan_amount

        if loan.end_date and loan.end_date >= date.today():
            current_loan_sum += loan.loan_amount

    # if current loans exceed approved limit, score is 0
    if current_loan_sum > customer.approved_limit:
        return 0

    score = 0

    # past loans paid on time (max 30 pts)
    if total_emis > 0:
        on_time_ratio = on_time_emis / total_emis
        score += on_time_ratio * 30

    # number of loans taken (max 20 pts)
    if total_loans >= 5:
        score += 20
    else:
        score += (total_loans / 5) * 20

    # loan activity in current year (max 20 pts)
    if current_year_loans == 0:
        score += 20
    elif current_year_loans <= 2:
        score += 10
    else:
        score += 5

    # loan approved volume (max 30 pts)
    if total_loan_volume <= customer.approved_limit:
        score += 30
    elif total_loan_volume <= customer.approved_limit * 2:
        score += 15
    else:
        score += 5

    return min(round(score), 100)


def calculate_monthly_installment(loan_amount, annual_interest_rate, tenure_months):
    # emi using compound interest formula
    if annual_interest_rate == 0:
        return round(loan_amount / tenure_months, 2) if tenure_months > 0 else 0

    monthly_rate = (annual_interest_rate / 100) / 12
    numerator = loan_amount * monthly_rate * math.pow(1 + monthly_rate, tenure_months)
    denominator = math.pow(1 + monthly_rate, tenure_months) - 1

    if denominator == 0:
        return round(loan_amount / tenure_months, 2)

    emi = numerator / denominator
    return round(emi, 2)


@api_view(['POST'])
def register_customer(request):
    serializer = CustomerRegistrationSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    data = serializer.validated_data

    # approved limit = 36 * monthly salary, rounded to nearest lakh
    raw_limit = 36 * data['monthly_income']
    approved_limit = round(raw_limit / 100000) * 100000

    customer = Customer.objects.create(
        first_name=data['first_name'],
        last_name=data['last_name'],
        age=data['age'],
        phone_number=data['phone_number'],
        monthly_salary=data['monthly_income'],
        approved_limit=approved_limit,
    )

    response_data = {
        'customer_id': customer.id,
        'name': f"{customer.first_name} {customer.last_name}",
        'age': customer.age,
        'monthly_income': customer.monthly_salary,
        'approved_limit': customer.approved_limit,
        'phone_number': customer.phone_number,
    }

    response_serializer = CustomerRegistrationResponseSerializer(data=response_data)
    response_serializer.is_valid()
    return Response(response_serializer.data, status=status.HTTP_201_CREATED)


@api_view(['POST'])
def check_eligibility(request):
    serializer = CheckEligibilityRequestSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    data = serializer.validated_data

    try:
        customer = Customer.objects.get(id=data['customer_id'])
    except Customer.DoesNotExist:
        return Response(
            {'error': 'Customer not found.'},
            status=status.HTTP_404_NOT_FOUND,
        )

    credit_score = calculate_credit_score(customer)
    loan_amount = data['loan_amount']
    interest_rate = data['interest_rate']
    tenure = data['tenure']

    # corrected interest rate based on credit score slab
    if credit_score > 50:
        corrected_interest_rate = interest_rate
    elif credit_score > 30:
        corrected_interest_rate = max(interest_rate, 12)
    elif credit_score > 10:
        corrected_interest_rate = max(interest_rate, 16)
    else:
        corrected_interest_rate = interest_rate

    # check if existing emis already exceed 50% of salary
    current_loans = Loan.objects.filter(customer=customer, end_date__gte=date.today())
    total_current_emis = sum(loan.monthly_repayment for loan in current_loans)

    if credit_score <= 10:
        approval = False
    elif total_current_emis > 0.5 * customer.monthly_salary:
        approval = False
    else:
        approval = True

    monthly_installment = calculate_monthly_installment(
        loan_amount, corrected_interest_rate, tenure
    )

    response_data = {
        'customer_id': customer.id,
        'approval': approval,
        'interest_rate': interest_rate,
        'corrected_interest_rate': corrected_interest_rate,
        'tenure': tenure,
        'monthly_installment': monthly_installment,
    }

    response_serializer = CheckEligibilityResponseSerializer(data=response_data)
    response_serializer.is_valid()
    return Response(response_serializer.data, status=status.HTTP_200_OK)


@api_view(['POST'])
def create_loan(request):
    serializer = CreateLoanRequestSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    data = serializer.validated_data

    try:
        customer = Customer.objects.get(id=data['customer_id'])
    except Customer.DoesNotExist:
        return Response(
            {'error': 'Customer not found.'},
            status=status.HTTP_404_NOT_FOUND,
        )

    credit_score = calculate_credit_score(customer)
    loan_amount = data['loan_amount']
    interest_rate = data['interest_rate']
    tenure = data['tenure']

    # corrected interest rate based on credit score slab
    if credit_score > 50:
        corrected_interest_rate = interest_rate
    elif credit_score > 30:
        corrected_interest_rate = max(interest_rate, 12)
    elif credit_score > 10:
        corrected_interest_rate = max(interest_rate, 16)
    else:
        corrected_interest_rate = interest_rate

    # check if existing emis already exceed 50% of salary
    current_loans = Loan.objects.filter(customer=customer, end_date__gte=date.today())
    total_current_emis = sum(loan.monthly_repayment for loan in current_loans)

    approval = False
    message = ''
    if credit_score <= 10:
        message = 'Loan not approved: credit score too low.'
    elif total_current_emis > 0.5 * customer.monthly_salary:
        message = 'Loan not approved: total EMIs exceed 50% of monthly salary.'
    else:
        approval = True

    monthly_installment = calculate_monthly_installment(
        loan_amount, corrected_interest_rate, tenure
    )

    loan_id = None
    if approval:
        from dateutil.relativedelta import relativedelta

        start = date.today()
        end = start + relativedelta(months=tenure)

        loan = Loan.objects.create(
            customer=customer,
            loan_amount=loan_amount,
            tenure=tenure,
            interest_rate=corrected_interest_rate,
            monthly_repayment=monthly_installment,
            emis_paid_on_time=0,
            start_date=start,
            end_date=end,
        )
        loan_id = loan.id
        message = 'Loan approved.'

    response_data = {
        'loan_id': loan_id,
        'customer_id': customer.id,
        'loan_approved': approval,
        'message': message,
        'monthly_installment': monthly_installment if approval else 0,
    }

    response_serializer = CreateLoanResponseSerializer(data=response_data)
    response_serializer.is_valid()
    return Response(response_serializer.data, status=status.HTTP_200_OK)


@api_view(['GET'])
def view_loan(request, loan_id):
    try:
        loan = Loan.objects.select_related('customer').get(id=loan_id)
    except Loan.DoesNotExist:
        return Response(
            {'error': 'Loan not found.'},
            status=status.HTTP_404_NOT_FOUND,
        )

    response_data = {
        'loan_id': loan.id,
        'customer': LoanCustomerSerializer(loan.customer).data,
        'loan_amount': loan.loan_amount,
        'interest_rate': loan.interest_rate,
        'monthly_installment': loan.monthly_repayment,
        'tenure': loan.tenure,
    }

    serializer = ViewLoanSerializer(data=response_data)
    serializer.is_valid()
    return Response(serializer.data, status=status.HTTP_200_OK)


@api_view(['GET'])
def view_loans(request, customer_id):
    try:
        customer = Customer.objects.get(id=customer_id)
    except Customer.DoesNotExist:
        return Response(
            {'error': 'Customer not found.'},
            status=status.HTTP_404_NOT_FOUND,
        )

    current_loans = Loan.objects.filter(
        customer=customer,
        end_date__gte=date.today(),
    )

    loans_data = []
    for loan in current_loans:
        repayments_left = loan.tenure - loan.emis_paid_on_time
        if repayments_left < 0:
            repayments_left = 0

        loans_data.append({
            'loan_id': loan.id,
            'loan_amount': loan.loan_amount,
            'interest_rate': loan.interest_rate,
            'monthly_installment': loan.monthly_repayment,
            'repayments_left': repayments_left,
        })

    serializer = ViewLoansListSerializer(data=loans_data, many=True)
    serializer.is_valid()
    return Response(serializer.data, status=status.HTTP_200_OK)
