# Biometric Identity Verification System

A web-based **Biometric Identity Verification System** developed as part of a project for **Kerala State IT Mission**. The system enables secure identity registration and verification using facial biometrics and OCR-based extraction of information from government-issued identity documents.

---

## Project Overview

The application combines **Computer Vision**, **OCR**, and **Biometric Authentication** to automate the identity verification process. It extracts facial features and identity details from uploaded images, stores them securely, and verifies identities using facial similarity metrics.

---

## Features

- Face-based biometric identity verification
- OCR-based extraction of identity card details
- Support for multiple government-issued ID cards
- Automatic issuing authority detection
- Facial feature extraction using MediaPipe
- Verification using:
  - Euclidean Distance
  - Cosine Similarity
  - Weighted Final Score
- Role-based authentication
  - Admin
  - Centre User (Akshaya Centres)
- User management
- Registration history
- Verification history
- Activity logging
- Centralized MySQL database
- REST API integration
- Auto-refresh of records across users

---

## Technology Stack

### Backend

- Python
- Flask / FastAPI
- OpenCV
- MediaPipe
- EasyOCR
- SQLAlchemy
- MySQL (XAMPP)

### Frontend

- HTML5
- CSS3
- JavaScript
- Bootstrap

### Database

- MySQL
- phpMyAdmin
- XAMPP

---

## Project Structure

```text
face_verification_project/
│
├── backend/
│   ├── app.py
│   ├── register.py
│   ├── member5.py
│   ├── database.py
│   ├── models/
│   ├── routes/
│   ├── uploads/
│   └── requirements.txt
│
├── frontend/
│   ├── index.html
│   ├── dashboard.html
│   ├── registration.html
│   ├── verification.html
│   ├── records.html
│   ├── accounts.html
│   ├── settings.html
│   ├── css/
│   ├── js/
│   └── assets/
│
├── README.md
└── .gitignore
```

---

## System Workflow

### Registration

1. User logs into the system.
2. Uploads an identity document.
3. Uploads a facial image.
4. OCR extracts:
   - Name
   - Document Number
   - Date of Birth
   - Address
   - Document Type
   - Issuing Authority
5. MediaPipe extracts facial ratios.
6. Data is stored in the MySQL database.

---

### Verification

1. User uploads an identity document.
2. User uploads a facial image.
3. Facial ratios are extracted.
4. The system compares facial features against registered identities.
5. Similarity is computed using:
   - Euclidean Distance
   - Cosine Similarity
   - Weighted Final Score
6. Matching identity details are displayed if verification succeeds.

---

## Database

The application uses **MySQL** through **XAMPP**.

### Main Tables

- users
- person
- facial_features
- identity_information
- verification_history
- activity_logs
- system_settings

---

## Installation

### Clone the repository

```bash
git clone https://github.com/anirudh-narayan-a/BIOMETRIC-VERIFICATION-.git
```

### Navigate to the project

```bash
cd BIOMETRIC-VERIFICATION-
```

### Install backend dependencies

```bash
pip install -r backend/requirements.txt
```

### Configure XAMPP

1. Start Apache
2. Start MySQL
3. Create the database
4. Import the SQL schema
5. Update database configuration in the backend

### Run Backend

```bash
cd backend
python app.py
```

or

```bash
uvicorn app:app --reload
```

### Run Frontend

Open the frontend in your browser or serve it using a local web server.

---

## Authentication

### Roles

### Admin

- Manage users
- Create Centre User accounts
- View all registrations
- View verification history
- Modify settings
- Monitor activity logs

### Centre User

- Register citizens
- Verify identities
- View centralized records

---

## Future Enhancements

- Liveness Detection
- Fingerprint Authentication
- QR Code Verification
- Aadhaar API Integration
- Face Anti-Spoofing
- Cloud Deployment
- Multi-factor Authentication

---

## Contributors

- **Anirudh Narayan A**
- Kerala State IT Mission Project Team

---

## License

This project was developed for academic and demonstration purposes as part of a project under **Kerala State IT Mission**.
