from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

hasher = PasswordHasher()

def hash_password(password):
    return hasher.hash(password)

def verify_password(password, password_hash):
    try:
        return hasher.verify(password_hash, password )
    except VerifyMismatchError:
        return False