from argon2 import PasswordHasher
from argon2.exception import VerifyMismatchError
import os

ph = PasswordHasher(
  time_cost = 3,
  memory_cost = 65534, # (64 Mib)
  parallelism = 1,
  hash_len = 32
)

def hash_password(plain_password: str) -> str:
  # encrypt password using Argon2id Algorithm
  return ph.hash(plain_password)

def verify_password(hashed_password: str, plain_password: str) -> bool:
  # Verify Password, function that running on constant-time to prevent timing attack
  if not hashed_password:
    return False

  try:
    ph.verify(hashed_password, plain_password)

    # param checking (memory/time)
    if ph.check_needs_rehash(hashed_password):
      pass

    return True
  except VerifyMismatchError:
    return False

def check_password_policy(plain_password: str, username: str = "", email: str = ""):
  if len(plain_password) < 12:
    return False, "The password must be at least 12 characters long."

  if len(plain_password) > 128:
    return False, "The password must not exceed 128 characters."

  if username and username.lower() in plain_password.lower():
    return False, "The password must not contain the username."

  return True, "OK"
