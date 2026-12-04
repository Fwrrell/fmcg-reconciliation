-- =============================================================================
-- FMCG Reconciliation System - Database Clean & Reset Script
-- File: backend/scripts/reset_clean_db.sql
-- 
-- Description:
--   Truncates all transactional and operational data (fresh start),
--   preserves alembic_version schema migration state,
--   resets app_user to only contain 1 Superadmin ('admin'),
--   ensures the 8 official FMCG divisions exist,
--   and links Superadmin to all 8 divisions as DIVISION_ADMIN.
-- =============================================================================

BEGIN;

-- 1. Truncate operational and transactional tables (and user_division)
-- RESTART IDENTITY resets sequences (auth_event_id_seq, login_rate_limit_id_seq, promo_audit_id_seq)
-- CASCADE handles any dependent foreign key constraints.
TRUNCATE TABLE
    import_row,
    import_batch,
    intake_item,
    intake_job,
    promo_code_alias,
    promo_audit,
    promo_entri,
    promo,
    document,
    auth_event,
    auth_session,
    password_token,
    login_rate_limit,
    rate_bucket,
    user_division
RESTART IDENTITY CASCADE;

-- 2. Ensure the 8 official FMCG divisions exist and are active
INSERT INTO division (id, code, label, principal, sort_order, is_active, created_at)
VALUES
    ('3f16e817-73ea-4597-833d-7c165c2e4c84', 'FFI', 'FFI', 'FFI', 1, true, NOW()),
    ('3bd32c3b-ca99-411f-a86b-aca886fb9749', 'FFI_HORECA', 'FFI Horeca', 'FFI', 2, true, NOW()),
    ('0513591b-ff1d-445d-bf7c-d9b1ffc4eb6e', 'ULI', 'ULI', 'ULI', 3, true, NOW()),
    ('e70f46e4-9d22-448b-85cc-ff0b2997cd02', 'UFS', 'UFS', 'UFS', 4, true, NOW()),
    ('68cce900-9b7e-4005-87bf-440811735da3', 'UNIPRO', 'UNIPRO', 'UNIPRO', 5, true, NOW()),
    ('cb02dc29-7a03-4f7b-b0d0-1365f4047051', 'KINO_MT', 'KINO MT', 'KINO', 6, true, NOW()),
    ('da393b23-8eb3-44d5-b73a-810dd5f19ee5', 'KINO_GT', 'KINO GT', 'KINO', 7, true, NOW()),
    ('d6da9778-b594-4282-81ae-a28c1a330eb0', 'KINO_PET', 'KINO PET', 'KINO', 8, true, NOW())
ON CONFLICT (code) DO UPDATE SET
    label = EXCLUDED.label,
    principal = EXCLUDED.principal,
    sort_order = EXCLUDED.sort_order,
    is_active = true;

-- Remove any unofficial divisions if any exist
DELETE FROM division WHERE code NOT IN (
    'FFI', 'FFI_HORECA', 'ULI', 'UFS', 'UNIPRO', 'KINO_MT', 'KINO_GT', 'KINO_PET'
);

-- 3. Reset app_user: Delete all non-admin users, upsert clean superadmin
DELETE FROM app_user WHERE username != 'admin';

INSERT INTO app_user (
    id,
    username,
    email,
    full_name,
    password_hash,
    status,
    is_admin,
    token_version,
    failed_login_count,
    locked_until,
    last_login_at,
    must_change_password,
    last_division_id,
    created_at,
    updated_at
)
VALUES (
    '04ed8016-686f-4581-bc9f-c186d75a7a52',
    'admin',
    'admin@fmcg-rekon.local',
    'Super Administrator',
    '$argon2id$v=19$m=65536,t=3,p=1$Os/epiYtbreoEg1xsSgeXQ$ugaKLWfi4IdhLzIo00jBFbqGQ2ks2VOn6WqR5aFpXLs',
    'ACTIVE',
    true,
    0,
    0,
    NULL,
    NULL,
    false,
    (SELECT id FROM division WHERE code = 'FFI' LIMIT 1),
    NOW(),
    NOW()
)
ON CONFLICT (username) DO UPDATE SET
    email = EXCLUDED.email,
    full_name = EXCLUDED.full_name,
    password_hash = EXCLUDED.password_hash,
    status = 'ACTIVE',
    is_admin = true,
    token_version = 0,
    failed_login_count = 0,
    locked_until = NULL,
    last_login_at = NULL,
    must_change_password = false,
    last_division_id = EXCLUDED.last_division_id,
    updated_at = NOW();

-- Double check to ensure no extra users remain
DELETE FROM app_user WHERE username != 'admin';

-- 4. Connect Superadmin to all 8 divisions as DIVISION_ADMIN
INSERT INTO user_division (id, user_id, division_id, role, granted_by, granted_at)
SELECT
    gen_random_uuid(),
    u.id,
    d.id,
    'DIVISION_ADMIN',
    u.id,
    NOW()
FROM app_user u
CROSS JOIN division d
WHERE u.username = 'admin';

COMMIT;
