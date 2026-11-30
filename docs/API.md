# API

Base URL: `http://localhost:5000/api`

All requests and responses are JSON.

## Authentication

- **Access token** — send it as `Authorization: Bearer <token>`. Lives 15 minutes.
- **Refresh token** — sent automatically by the browser as a cookie on `/api/auth/*`.
  JavaScript cannot read it.

The refresh cookie is set by `login` and replaced by `refresh`:

| Attribute | Value |
|---|---|
| Name | `rt` (development) · `__Secure-rt` (production) |
| `HttpOnly` | yes |
| `SameSite` | `Lax` |
| `Secure` | only when `APP_ENV=production` |
| `Path` | `/api/auth` |
| `Max-Age` | 3600 seconds |

## Errors

Every failure uses the same shape, and `code` is stable:

```json
{
  "error": {
    "code": "AUTH_INVALID_CREDENTIALS",
    "message": "Username atau password salah."
  }
}
```

| Code | HTTP | Meaning |
|---|:-:|---|
| `AUTH_BAD_REQUEST` | 400 | body is not JSON, field missing, or a field is too long |
| `AUTH_INVALID_CREDENTIALS` | 401 | wrong password, or the user does not exist |
| `AUTH_ACCOUNT_INACTIVE` | 403 | account is `SUSPENDED` or `INVITED` |
| `AUTH_ACCOUNT_LOCKED` | 423 | too many failed attempts; try again later |
| `AUTH_SESSION_EXPIRED` | 401 | refresh token unknown, or the session is idle/absolute expired |
| `AUTH_SESSION_REVOKED` | 401 | session was logged out or revoked by reuse detection |
| `AUTH_TOKEN_MISSING` | 401 | `Authorization` header absent or malformed |
| `AUTH_TOKEN_INVALID` | 401 | token signature invalid, or user no longer exists |
| `AUTH_TOKEN_EXPIRED` | 401 | access token past its `exp` |
| `AUTH_TOKEN_REVOKED` | 401 | `ver` in the token is older than the user's `token_version` |

`AUTH_INVALID_CREDENTIALS` is returned for both an unknown username and a wrong
password. That is deliberate: the endpoint must not reveal which accounts exist.

## Endpoints

### GET /api/status

Health check used by the setup guide.

```json
{ "status": "OK", "message": "Connection Backend Success!" }
```

### POST /api/auth/login

```json
{ "username": "admin", "password": "..." }
```

`username` also accepts the email address. Both are matched case-insensitively.

```json
{
  "access_token": "eyJhbGciOi...",
  "token_type": "Bearer",
  "expires_in": 900,
  "user": { "id": "uuid", "username": "admin", "full_name": "Super Administrator", "status": "ACTIVE" },
  "divisions": [ { "id": "uuid", "code": "FFI", "label": "FFI", "role": "DIVISION_ADMIN" } ],
  "active_division_id": "uuid",
  "active_division_code": "FFI",
  "must_change_password": true
}
```

Response header: `Set-Cookie: rt=...; HttpOnly; Path=/api/auth; SameSite=Lax`.

Notes:

- Five wrong passwords lock the account for 15 minutes (`423`). The lock survives
  a server restart because it is stored in the database.
- Response carries `Cache-Control: no-store`.

### POST /api/auth/refresh

No body. The browser sends the cookie.

```json
{ "access_token": "eyJhbGciOi...", "token_type": "Bearer", "expires_in": 900 }
```

Every call rotates the token and returns a new `Set-Cookie`. Replaying a token
that was already rotated:

- inside the 30 second grace window → `401 AUTH_SESSION_EXPIRED` (a second tab
  raced; the family is kept),
- outside the grace window → `401 AUTH_SESSION_REVOKED`, and the whole family is
  revoked and `token_version` is increased.

### POST /api/auth/logout

No body. Revokes the current session on the server and deletes the cookie.

```
204 No Content
```

Calling it twice is safe; the second call also returns `204`.

### GET /api/auth/me

Requires `Authorization: Bearer <access token>`.

```json
{
  "user": { "id": "uuid", "username": "admin", "full_name": "Super Administrator", "status": "ACTIVE" },
  "divisions": [ { "id": "uuid", "code": "FFI", "label": "FFI", "role": "DIVISION_ADMIN" } ],
  "active_division_id": "uuid",
  "active_division_code": "FFI",
  "permissions": [],
  "must_change_password": true
}
```

The active division comes from the token, not from a query parameter.

## Business errors

Credit note (CN) and recap endpoints return their own codes in the same error
envelope. The division always comes from `X-Division-Id` or `division_id`, and
every one of them is checked against the user's memberships.

| Code | HTTP | Meaning |
|---|:-:|---|
| `CN_DUPLICATE` | 409 | that CN number is already recorded in the division |
| `CN_NOT_EDITABLE` | 409 | the CN is approved, locked, or not editable in its status |
| `CN_SELF_APPROVAL` | 403 | the maker tried to approve their own record |
| `CN_ALOKASI_TIDAK_LENGKAP` | 422 | the allocation total does not match `total_cn` |
| `CN_ALOKASI_LAST` | 409 | the last remaining allocation cannot be removed |
| `CN_KOREKSI_INVALID` | 422 | the correction does not point at a valid CN |
| `CN_USAGE_NOMOR_DUPLIKAT` | 409 | that usage number is already used in the division |
| `CN_USAGE_TIDAK_SEIMBANG` | 422 | the DO total and the CN total do not match |
| `CN_USAGE_SIGN_TIDAK_KONSISTEN` | 422 | one document mixes deduction and reversal signs |
| `CN_USAGE_NOT_EDITABLE` | 409 | the usage document is approved or locked |
| `AGING_STATUS_TIDAK_DIKENAL` | 422 | the requested aging status is not one of the four |
| `DIVISION_FORBIDDEN` | 403 | the record belongs to another division |

## Credit notes

| Method | Path | Permission |
|---|---|---|
| `GET` | `/api/cn` | `cn.read` |
| `POST` | `/api/cn` | `cn.write` |
| `GET` | `/api/cn/{id}` | `cn.read` |
| `PATCH` | `/api/cn/{id}` | `cn.write` |
| `POST` | `/api/cn/{id}/submit` | `cn.write` |
| `POST` | `/api/cn/{id}/approve` | `cn.approve` |
| `POST` | `/api/cn/{id}/reject` | `cn.approve` |
| `POST` | `/api/cn/{id}/alokasi` | `cn.write` |
| `PATCH` | `/api/cn/{id}/alokasi/{alokasiId}` | `cn.write` |
| `DELETE` | `/api/cn/{id}/alokasi/{alokasiId}` | `cn.write` |
| `POST` | `/api/cn/{id}/koreksi` | `cn.write` |
| `GET` | `/api/cn/search` | `cn.read` |

One CN number is recorded once per division. A CN may cover several claims; the
allocation list then has to add up to `total_cn`.

```json
POST /api/cn
{
  "no_cn": "CN000000-000001",
  "tgl_cn": "2026-07-15",
  "total_cn": 9000000,
  "alokasi": [
    { "claim_id": "…", "nominal": 6000000 },
    { "claim_id": "…", "nominal": 3000000 }
  ]
}
```

## CN usage

| Method | Path | Permission |
|---|---|---|
| `GET` | `/api/cn-terpakai` | `cn.read` |
| `POST` | `/api/cn-terpakai` | `cn.usage` |
| `GET` | `/api/cn-terpakai/{id}` | `cn.read` |
| `PATCH` | `/api/cn-terpakai/{id}` | `cn.usage` |
| `POST` | `/api/cn-terpakai/{id}/submit` | `cn.usage` |
| `POST` | `/api/cn-terpakai/{id}/approve` | `cn.approve` |
| `POST` | `/api/cn-terpakai/{id}/reject` | `cn.approve` |
| `POST` | `/api/cn-terpakai/{id}/koreksi` | `cn.usage` |
| `GET` | `/api/cn-terpakai/{id}/usulan` | `cn.read` |
| `PATCH` | `/api/cn-terpakai/{id}/link/{linkId}` | `cn.usage` |

Amounts are entered as positive deductions; the server stores them as negative
and keeps the convention on the document. A document is submitted only when the
DO rows and the CN amounts balance within the division tolerance.

A BR4 bank/GL export is accepted by the existing `POST /api/imports` with
`file_type=CN_BR4` and posted through the usual staging flow.

## Recap

| Method | Path | Permission |
|---|---|---|
| `GET` | `/api/rekap/aging` | `rekap.read` |
| `GET` | `/api/rekap/aging/detail` | `rekap.read` |
| `GET` | `/api/rekap/aging/export.xlsx` | `rekap.export` |
| `GET` | `/api/rekap/buku-besar/export.xlsx` | `rekap.export` |
| `GET` | `/api/rekap/selisih-definisi` | `rekap.read` |

Aging is derived from approved transactions every time it is read; it is never
stored. Each program and month lands in exactly one status, checked in this
order: `SELESAI`, `SUDAH_CN_BELUM_DIPAKAI`, `SUDAH_CLAIM_BELUM_CN`, `BELUM_CLAIM`.
Rows that cannot be classified are reported separately as anomalies and never
join the totals.

## Suggested frontend flow

```
app start
   └─ POST /auth/refresh            no cookie yet? → 401 → show login
        └─ keep access_token in memory
             ├─ GET /auth/me        to restore the user and division
             └─ on any 401 AUTH_TOKEN_EXPIRED
                   └─ POST /auth/refresh once, then retry the original request
```

Never store the access token in `localStorage`: that is what the cookie design
avoids. Keep it in a module variable or in memory state.
