# Credit Approval System - Code Documentation

this document explains how the entire codebase works, file by file.

---

## how the project is structured

```
assignment/
├── config/              # django project config (settings, urls, celery)
├── apps/core/           # main app with all the api logic
├── data/                # excel files for initial data (customer_data.xlsx, loan_data.xlsx)
├── docker-compose.yml   # runs everything (postgres, redis, django, celery)
├── Dockerfile           # builds the django container
├── manage.py            # django entry point
└── requirements.txt     # python dependencies
```

---

## config/ folder

### config/settings.py

standard django settings file. important parts:

- uses postgresql as the database (connects to a docker container named `db`)
- celery is configured to use redis as the message broker
- rest framework is set to only return json responses
- `DATA_DIR` points to the `data/` folder where the excel files live

### config/celery.py

sets up the celery app. it reads settings from django and auto-discovers tasks from installed apps (so it finds `apps.core.tasks` automatically).

### config/**init**.py

imports the celery app so it loads when django starts. without this, celery tasks wouldn't be registered.

### config/urls.py

root url config. just includes the core app urls at the root level and the admin panel at `/admin/`.

---

## apps/core/ folder

this is where all the actual logic lives.

### models.py

two models:

**Customer**

- `first_name`, `last_name` - name
- `age` - customer age
- `phone_number` - stored as BigIntegerField because indian phone numbers are 10 digits
- `monthly_salary` - their monthly income
- `approved_limit` - max total loan amount they can have (calculated during registration)
- `current_debt` - tracks current debt (default 0)

**Loan**

- `customer` - foreign key to Customer
- `loan_amount` - how much they borrowed
- `tenure` - loan duration in months
- `interest_rate` - annual interest rate
- `monthly_repayment` - the emi amount
- `emis_paid_on_time` - how many emis were paid on time (used for credit scoring)
- `start_date`, `end_date` - loan period

### serializers.py

drf serializers that validate incoming request data and format outgoing responses. there's a request and response serializer for each endpoint:

- `CustomerRegistrationSerializer` / `CustomerRegistrationResponseSerializer` - for /register
- `CheckEligibilityRequestSerializer` / `CheckEligibilityResponseSerializer` - for /check-eligibility
- `CreateLoanRequestSerializer` / `CreateLoanResponseSerializer` - for /create-loan
- `LoanCustomerSerializer` - nested customer data inside loan detail
- `ViewLoanSerializer` - for /view-loan/<id>
- `ViewLoansListSerializer` - for /view-loans/<customer_id>

### views.py

this is the main file. has two helper functions and five api views.

**helper: calculate_credit_score(customer)**

takes a customer object and returns a score from 0 to 100. the score is built from 4 components:

1. past loans paid on time (max 30 points) - ratio of on-time emis to total tenure across all loans
2. number of loans taken (max 20 points) - having 5+ loans gives full marks
3. loan activity in current year (max 20 points) - no new loans this year = 20 pts, 1-2 = 10 pts, 3+ = 5 pts
4. loan approved volume (max 30 points) - if total loan volume is within approved limit = 30 pts

there's also a hard rule: if the sum of all current (active) loans exceeds the customer's approved limit, score is immediately 0.

**helper: calculate_monthly_installment(loan_amount, annual_interest_rate, tenure_months)**

calculates emi using the compound interest formula:

```
emi = P * r * (1+r)^n / ((1+r)^n - 1)
```

where P = loan amount, r = monthly interest rate (annual/12/100), n = tenure in months.

if interest rate is 0, just divides the loan amount equally across months.

**view: register_customer (POST /register/)**

1. validates the request body (first_name, last_name, age, monthly_income, phone_number)
2. calculates approved_limit = 36 \* monthly_income, rounded to nearest lakh (100000)
3. creates the customer in the database
4. returns customer details with the generated id and approved limit

**view: check_eligibility (POST /check-eligibility/)**

1. validates request (customer_id, loan_amount, interest_rate, tenure)
2. looks up the customer, returns 404 if not found
3. calculates their credit score
4. determines the corrected interest rate based on credit score:
   - score > 50: keep the requested rate
   - score 31-50: rate must be at least 12%
   - score 11-30: rate must be at least 16%
   - score <= 10: keep the requested rate (but loan will be denied anyway)
5. checks approval:
   - score <= 10: denied
   - existing emis > 50% of salary: denied
   - otherwise: approved
6. calculates monthly emi using the corrected rate
7. returns approval status, corrected rate, and emi amount

**view: create_loan (POST /create-loan/)**

same logic as check_eligibility but actually creates the loan if approved:

1. runs the same credit score and eligibility checks
2. if approved, creates a Loan record with start_date = today and end_date = today + tenure months
3. returns loan_id (or null if denied), approval status, and a message

**view: view_loan (GET /view-loan/<loan_id>/)**

1. looks up the loan by id (with customer data pre-loaded using select_related)
2. returns loan details along with nested customer info (id, name, phone, age)

**view: view_loans (GET /view-loans/<customer_id>/)**

1. looks up the customer, returns 404 if not found
2. gets all their active loans (where end_date >= today)
3. for each loan, calculates repayments_left = tenure - emis_paid_on_time
4. returns a list of loan summaries

### tasks.py

celery background tasks for loading the initial data from excel files:

**ingest_customer_data**

- reads `data/customer_data.xlsx` using openpyxl
- skips any empty rows (the excel file has trailing empty rows)
- bulk creates all customers in one database call

**ingest_loan_data**

- reads `data/loan_data.xlsx`
- only creates loans for customers that exist in the database
- converts datetime objects to date objects (excel dates come as datetime)
- bulk creates all loans

these tasks are chained: customer ingestion runs first, then loan ingestion starts automatically after it finishes.

### management/commands/ingest_data.py

a django management command (`python manage.py ingest_data`) that dispatches the celery tasks. it chains customer ingestion -> loan ingestion so loans are only loaded after all customers exist. this command runs automatically when the docker container starts.

### urls.py

maps url paths to view functions:

- `register/` -> register_customer
- `check-eligibility/` -> check_eligibility
- `create-loan/` -> create_loan
- `view-loan/<int:loan_id>/` -> view_loan
- `view-loans/<int:customer_id>/` -> view_loans

### admin.py

registers Customer and Loan models in django admin so you can view/edit data at `/admin/`.

---

## docker setup

### Dockerfile

- uses python 3.12 slim image
- installs system dependencies for psycopg2 (postgres driver)
- copies the code and installs python packages from requirements.txt

### docker-compose.yml

runs 4 services:

1. **db** - postgresql 15, stores all the data, persists using a docker volume
2. **redis** - redis 7, used as celery's message broker
3. **web** - the django app. waits for the database to be ready, runs migrations, triggers data ingestion, then starts the dev server on port 8000
4. **celery_worker** - runs celery worker that processes background tasks (data ingestion)

all services share the same docker network so they can talk to each other by name.

---

## how the data flows

1. docker starts -> web container waits for postgres to be ready
2. migrations run (creates the database tables)
3. `python manage.py ingest_data` sends celery tasks to redis
4. celery worker picks up the tasks and loads excel data into postgres
5. server starts on port 8000
6. api requests come in -> views.py handles them -> reads/writes to postgres -> returns json

---

## the credit score logic in detail

the score has 4 components that add up to max 100:

| component             | max points | how it works                                     |
| --------------------- | ---------- | ------------------------------------------------ |
| on-time payments      | 30         | (emis paid on time / total tenure) \* 30         |
| loan history count    | 20         | 5+ loans = 20, otherwise (count/5) \* 20         |
| current year activity | 20         | 0 new loans = 20, 1-2 = 10, 3+ = 5               |
| loan volume           | 30         | within limit = 30, up to 2x limit = 15, over = 5 |

special rule: if sum of all active loan amounts > approved_limit, score = 0 regardless.

credit score then determines both approval and interest rate correction:

| credit score | interest rate rule  | approval                  |
| ------------ | ------------------- | ------------------------- |
| > 50         | keep requested rate | yes                       |
| 31 - 50      | at least 12%        | yes (if emi check passes) |
| 11 - 30      | at least 16%        | yes (if emi check passes) |
| <= 10        | n/a                 | no                        |

additional denial: if total existing monthly emis > 50% of monthly salary, loan is denied regardless of credit score.

---

## requirements.txt breakdown

- **django** - web framework
- **djangorestframework** - builds rest apis on top of django
- **celery** - runs background tasks (data ingestion)
- **redis** - python client for redis (celery's broker)
- **psycopg2-binary** - postgresql database driver
- **openpyxl** - reads excel files
- **django-celery-beat** - periodic task scheduler (included but not actively used)
- **python-dateutil** - used for relativedelta to calculate loan end dates
