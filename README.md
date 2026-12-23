# Intercity Travel Disruption Assistant (TravelAssist)

**Home Page and Authentication System**

TravelAssist is a modern full-stack web application designed to help intercity travelers recover from train delays, bus cancellations, missed connections, and major travel disruptions. Module 1 establishes the responsive six-section landing page, traveler registration and login, administrator login, role-based access control (RBAC), and SQLite database persistence.

---
**Key Features**
**Traveler Platform**

Authentication & OTP Recovery: Registration with Indian 10-digit mobile number validation, bcrypt password hashing, JWT session auth, and 6-digit email OTP password reset.

Smart Journey Recovery Dashboard: Submit disrupted journey details and view ranked Direct, Connecting, and Multi-Modal route cards with filters (AI Recommended, Cheapest, Fastest, Earliest Departure, Fewest Transfers, Transport Type, Route Type, Max Duration) and side-by-side comparison.

Dynamic Bus Handling & Official Booking Links: Displays "Multiple departure times available" for multi-schedule buses without inventing times, and provides direct links to portals such as IRCTC, ConfirmTkt, RedBus, and IndiGo.

AI Recovery Assistant (NLP Chat): Conversational assistant backed by rule/regex intent extraction and SQLite session memory (chat_sessions, chat_messages, conversation_context).

Previous Searches & Recovery Plans: Save search snapshots, bookmark recovery routes, and track Saved vs. Recovered plans.
------

## Technology Stack

- **Frontend:** React.js, Vite, JavaScript, HTML5, CSS3, React Router DOM, Lucide React
- **Backend:** Python, FastAPI, SQLAlchemy, Pydantic, PyJWT, bcrypt
- **Database:** SQLite

---

## Project Structure

```text
Travel Assistant/
├── backend/
│   ├── app/
│   │   ├── database/
│   │   │   ├── __init__.py
│   │   │   ├── connection.py
│   │   │   └── seed.py
│   │   ├── models/
│   │   │   ├── __init__.py
│   │   │   ├── admin.py
│   │   │   └── user.py
│   │   ├── routes/
│   │   │   ├── __init__.py
│   │   │   ├── admin.py
│   │   │   └── auth.py
│   │   ├── schemas/
│   │   │   ├── __init__.py
│   │   │   └── auth.py
│   │   ├── services/
│   │   │   ├── __init__.py
│   │   │   ├── auth_service.py
│   │   │   └── security.py
│   │   ├── __init__.py
│   │   ├── config.py
│   │   └── main.py
│   ├── .env.example
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── assets/
│   │   │   └── TravelIllustrations.jsx
│   │   ├── components/
│   │   │   ├── Navbar.jsx
│   │   │   └── ProtectedRoute.jsx
│   │   ├── pages/
│   │   │   ├── AdminDashboardPage.jsx
│   │   │   ├── AdminLoginPage.jsx
│   │   │   ├── ForgotPasswordPage.jsx
│   │   │   ├── HomePage.jsx
│   │   │   ├── LoginPage.jsx
│   │   │   ├── RegisterPage.jsx
│   │   │   └── UserDashboardPage.jsx
│   │   ├── sections/
│   │   │   ├── AboutSection.jsx
│   │   │   ├── ContactSection.jsx
│   │   │   ├── FeaturesSection.jsx
│   │   │   ├── HeroSection.jsx
│   │   │   ├── HowItWorksSection.jsx
│   │   │   └── ServicesSection.jsx
│   │   ├── services/
│   │   │   ├── api.js
│   │   │   └── authService.js
│   │   ├── App.jsx
│   │   ├── index.css
│   │   └── main.jsx
│   ├── .env.example
│   ├── index.html
│   ├── package.json
│   └── vite.config.js
├── .gitignore
└── README.md
```

---

## Setup Instructions

### 1. Backend Setup (FastAPI + SQLite)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `backend\.env` and configure:
- `JWT_SECRET_KEY` (use a strong random string of at least 32 characters)
- `ADMIN_USERNAME`, `ADMIN_EMAIL`, and `ADMIN_PASSWORD` for the initial administrator account

Seed the initial administrator account into SQLite:

```powershell
python -m app.database.seed
```

Start the FastAPI backend server:

```powershell
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

The API documentation will be available at `http://127.0.0.1:8000/docs`.

---

### 2. Frontend Setup (React + Vite)

Open a second terminal:

```powershell
cd frontend
npm install
Copy-Item .env.example .env
npm run dev
```

The React application will be served at `http://localhost:5173`.

---

## API Endpoints (Module 1)

| Method | Endpoint | Access | Description |
| --- | --- | --- | --- |
| `POST` | `/api/auth/register` | Public | Register a new traveler account (bcrypt hashed password, unique email) |
| `POST` | `/api/auth/login` | Public | Authenticate traveler and issue JWT (`remember_me` extends expiry) |
| `GET` | `/api/auth/me` | Authenticated | Return current traveler or admin profile |
| `POST` | `/api/admin/login` | Public (Admin credentials) | Authenticate administrator by email or username and issue admin JWT |
| `GET` | `/api/admin/overview` | Admin Only (RBAC) | Return protected admin dashboard metrics |
| `GET` | `/api/health` | Public | Backend health check |
