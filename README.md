# 🌱 GREENIFY — Smart Plant Care & E-Commerce System

🎓 **Graduation Project — Helwan National University**
Faculty of Humanities, Commerce and Business Administration
Business Informatics and Digital Transformation (BIDT)

---

## 👨‍💻 Team Members

| Name                    | ID        |
| ----------------------- | --------- |
| Youssef Tarek Mohammed  | 971221408 |
| Khalid Samy Abd-Elzaher | 971221103 |
| Mahmoud Ahmed Saad      | 971221304 |
| Hesham Amr Mohammed     | 971221386 |
| Mariam Hossam           | 971221320 |
| Nada Mohamed            | 971221366 |

---

## 📌 Project Overview

**Greenify** is a full-stack smart platform that combines:

🌿 Plant care assistance
🛍 E-commerce system
💐 Bouquet customization
🤖 AI-powered plant diagnosis

The system is designed to help users **buy plants, care for them, and customize floral arrangements**, while also providing intelligent recommendations and diagnostics.

---

## 🧠 System Concept

Greenify is built as a **complete digital ecosystem** consisting of:

* Customer platform (shopping + plant care)
* Admin dashboard (management & analytics)
* AI module (plant disease diagnosis)

It follows a **modern client-server architecture** using:

* Frontend (React + Vite)
* Backend (FastAPI)
* Database (MySQL)

---

## 🏗 System Architecture

The system follows a layered architecture:

* **Client Layer** → React Application
* **API Layer** → FastAPI (RESTful APIs)
* **Data Layer** → MySQL Database

With:

* JWT Authentication
* Role-Based Access Control
* Clean Architecture (Services / Routers / Models)

---

## ✨ Core Features

### 🔐 Authentication System

* Secure login & registration
* JWT-based authentication
* Role-based authorization (Admin / User)

### 🛍 E-Commerce System

* Product browsing & filtering
* Cart management
* Order placement & tracking

### 💐 Bouquet Builder

* Customize flowers & colors
* Dynamic price calculation
* Save & manage custom bouquets

### 🤖 AI Plant Doctor

* Diagnose plant diseases from symptoms
* Suggest causes & treatments
* Confidence-based results

### 📊 Admin Dashboard

* Manage products, users, and orders
* View analytics & statistics
* Monitor system performance

---

## 🛠 Tech Stack

| Layer          | Technology   |
| -------------- | ------------ |
| Frontend       | React + Vite |
| Backend        | FastAPI      |
| Database       | MySQL        |
| ORM            | SQLAlchemy   |
| Authentication | JWT          |
| Styling        | Tailwind CSS |

---

## 🚀 Project Status

✅ Fully implemented system
✅ End-to-end functionality
✅ Ready for demonstration
✅ Designed for scalability

---

## 📸 API Documentation

Swagger UI:
http://localhost:8000/api/docs

---

## 🎯 Project Objectives

* Build a **real-world scalable system**
* Apply **full-stack development concepts**
* Integrate **AI-based features**
* Deliver a **practical business solution**

---

## 🔮 Future Enhancements

* Payment gateway integration
* AI model (ML-based instead of rule-based)
* Mobile application
* Cloud deployment (Docker + CI/CD)

---

## 📍 Developed By

Greenify Team — Helwan National University
Class of 2026 🎓

---

## ⭐ Support

If you like this project, give it a ⭐

---

## Run locally (from scratch)

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env            # defaults to a local SQLite file, no database server needed
SEED_PASSWORD="choose-a-password" python -m scripts.seed --reset   # bilingual demo data + users (admin@, seller1@, seller2@, buyer@greenify.local)
uvicorn app.main:app --reload   # API docs: http://localhost:8000/api/docs
```

Set `DATABASE_URL` for Postgres or MySQL. Set `FRONTEND_URL` to your frontend origin for CORS.
