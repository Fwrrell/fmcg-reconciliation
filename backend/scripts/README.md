# Database Scripts

Folder ini berisi skrip pemeliharaan database untuk sistem rekonsiliasi FMCG.

## `reset_clean_db.sql`

Skrip SQL idempotente untuk membersihkan seluruh data operasional dan transaksi tanpa merusak skema Alembic migration:

- **Tabel Transaksi & Operasional**: Dikosongkan (`TRUNCATE ... RESTART IDENTITY CASCADE`).
  - `import_row`
  - `import_batch`
  - `promo_audit`
  - `promo_entri`
  - `promo_code_alias`
  - `promo`
  - `intake_item`
  - `intake_job`
  - `document`
  - `auth_event`
  - `auth_session`
  - `login_rate_limit`
  - `password_token`
  - `rate_bucket`
- **Data Master**:
  - `division`: 8 divisi resmi (FFI, FFI_HORECA, ULI, UFS, UNIPRO, KINO_MT, KINO_GT, KINO_PET).
  - `app_user`: Hanya mempertahankan/membuat 1 Superadmin (`admin` / `admin@fmcg-rekon.local`, password `Admin#2026`).
  - `user_division`: Menghubungkan Superadmin ke seluruh 8 divisi dengan role `DIVISION_ADMIN`.
- **Skema Migrasi**:
  - `alembic_version`: Tetap dipertahankan (tidak dihapus/drop).

### Cara Menjalankan

#### Menggunakan PowerShell:
```powershell
$env:PGPASSWORD='root'
& "C:\Program Files\PostgreSQL\18\bin\psql.exe" -h 127.0.0.1 -p 5432 -U postgres -d fmcg_recon_db -f "backend/scripts/reset_clean_db.sql"
```

#### Menggunakan Bash / Linux / macOS:
```bash
PGPASSWORD=root psql -h 127.0.0.1 -p 5432 -U postgres -d fmcg_recon_db -f backend/scripts/reset_clean_db.sql
```
