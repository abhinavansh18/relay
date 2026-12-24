import hashlib

BLOCK = 1024 * 1024


def digest(data):
    return hashlib.sha256(data).hexdigest()
