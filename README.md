# FMCG Reconciliation WebApps (Monorepo)

## 📁 Struktur Folder Proyek (Monorepo)

```text
fmcg-rekon/
├── frontend/                  # Client (Vite + React + TS + Tailwind v4)
│   ├── .env.local             
│   ├── package.json           
│   ├── tailwind.config.js     
│   ├── vite.config.ts         
│   └── src/
│       ├── App.tsx            # Entry point UI
│       ├── main.tsx           # Entry point React DOM
│       ├── index.css          # Tailwind CSS Directives (@import)
│       ├── assets/            # Static Assets
│       ├── components/        # Component UI
│       │   ├── ui/            # Template Component (Shadcn)
│       │   └── layout/        # Page Layout
│       ├── pages/             # Page (Dashboard, Login, etc)
│       ├── services/          # API Comms
│       ├── store/             # Global State Management
│       ├── types/             # TypeScript Interfaces
│       └── utils/             
│
└── backend/                   # Server API (PyFlask + PostgreSQL)
    ├── .env                   
    ├── requirements.txt       
    ├── run.py                 
    ├── venv/                  
    └── app/                   # Main Module Application Factory
        ├── __init__.py        # Init Flask, CORS, SQLAlchemy, & Blueprint
        ├── config.py          # Environment & Configuration DB
        ├── models/            # Schema DB (PostgreSQL / SQLAlchemy)
        ├── routes/            # Endpoint API (Controller)
        ├── services/          # Business Logic
        └── utils/             
```

---

## ⚙️ Panduan Menjalankan Proyek (Development Mode)

Aplikasi ini menggunakan arsitektur monorepo dimana *Frontend* dan *Backend* dipisah. 

### 1. Menjalankan Backend (PyFlask)
1. Buka terminal baru dan masuk ke folder `backend`:
   ```bash
   cd backend
   ```
2. Aktifkan *virtual environment*:
   * **PowerShell:** `.\venv\Scripts\Activate.ps1`
   * **CMD:** `venv\Scripts\activate`
3. Jalankan server Flask:
   ```bash
   python run.py
   ```
   *Server akan jalan di `http://localhost:5000`*

### 2. Menjalankan Frontend (Vite + React)
1. Buka tab terminal baru dan masuk ke folder `frontend`:
   ```bash
   cd frontend
   ```
2. Jalankan server *development* menggunakan Bun:
   ```bash
   bun run dev
   ```
   *Aplikasi web terbuka di `http://localhost:5173`*

---
