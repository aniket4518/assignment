# Credit Approval System

A Django REST API-based credit approval system that evaluates customer loan eligibility based on historical data.

## Tech Stack

- **Python 3.12** + **Django 6.0** + **Django REST Framework**
- **PostgreSQL 15** — relational database
- **Redis 7** — Celery message broker
- **Celery** — background task processing for data ingestion
- **Docker & Docker Compose** — containerization

---

## Quick Start (Docker)

```bash
docker-compose up --build
```

This single command will:

1. Start PostgreSQL and Redis containers
2. Build the Django application
3. Run database migrations
4. Ingest customer and loan data via Celery background workers
5. Start the development server at `http://localhost:8000`

---

## API Endpoints

### 1. Register Customer — `POST /register/`

**Request:**

```json
{
  "first_name": "John",
  "last_name": "Doe",
  "age": 30,
  "monthly_income": 50000,
  "phone_number": 9876543210
}
```

**Response (201):**

```json
{
  "customer_id": 1,
  "name": "John Doe",
  "age": 30,
  "monthly_income": 50000,
  "approved_limit": 1800000,
  "phone_number": 9876543210
}
```

### 2. Check Eligibility — `POST /check-eligibility/`

**Request:**

```json
{
  "customer_id": 1,
  "loan_amount": 500000,
  "interest_rate": 15,
  "tenure": 24
}
```

**Response (200):**

```json
{
  "customer_id": 1,
  "approval": true,
  "interest_rate": 15.0,
  "corrected_interest_rate": 15.0,
  "tenure": 24,
  "monthly_installment": 24152.54
}
```

### 3. Create Loan — `POST /create-loan/`

**Request:**

```json
{
  "customer_id": 1,
  "loan_amount": 500000,
  "interest_rate": 15,
  "tenure": 24
}
```

**Response (200):**

```json
{
  "loan_id": 1,
  "customer_id": 1,
  "loan_approved": true,
  "message": "Loan approved.",
  "monthly_installment": 24152.54
}
```

### 4. View Loan — `GET /view-loan/<loan_id>/`

**Response (200):**

```json
{
  "loan_id": 1,
  "customer": {
    "id": 1,
    "first_name": "John",
    "last_name": "Doe",
    "phone_number": 9876543210,
    "age": 30
  },
  "loan_amount": 500000.0,
  "interest_rate": 15.0,
  "monthly_installment": 24152.54,
  "tenure": 24
}
```

### 5. View Customer Loans — `GET /view-loans/<customer_id>/`

**Response (200):**

```json
[
  {
    "loan_id": 1,
    "loan_amount": 500000.0,
    "interest_rate": 15.0,
    "monthly_installment": 24152.54,
    "repayments_left": 24
  }
]
```

---

## Project Structure

```
├── apps/
│   └── core/
│       ├── management/commands/   # Data ingestion command
│       ├── admin.py               # Admin registration
│       ├── models.py              # Customer & Loan models
│       ├── serializers.py         # DRF serializers
│       ├── tasks.py               # Celery background tasks
│       ├── urls.py                # API URL routing
│       └── views.py               # API view logic
├── config/
│   ├── celery.py                  # Celery configuration
│   ├── settings.py                # Django settings
│   ├── urls.py                    # Root URL config
│   └── wsgi.py                    # WSGI entry point
├── data/                          # Excel data files
├── docker-compose.yml             # Docker orchestration
├── Dockerfile                     # Container build
├── manage.py                      # Django CLI
├── README.md
└── requirements.txt
```

---

## Credit Score Calculation

The credit score (0–100) is calculated based on:

1. **Past loans paid on time** — ratio of on-time EMIs to total tenure
2. **Number of loans taken** — more history = higher score component
3. **Loan activity in current year** — fewer new loans is better
4. **Loan approved volume** — loans within approved limit score higher
5. **Current loans vs approved limit** — if exceeded, score = 0

### Loan Approval Rules

| Credit Score | Approval Rule                       |
| ------------ | ----------------------------------- |
| > 50         | Approve loan                        |
| 30–50        | Approve only if interest rate > 12% |
| 10–30        | Approve only if interest rate > 16% |
| ≤ 10         | Reject all loans                    |

Additional check: If total current EMIs > 50% of monthly salary → reject.
