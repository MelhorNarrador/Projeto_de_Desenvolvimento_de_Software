import os

from cryptography.fernet import Fernet

fernet = Fernet(os.environ["ENCRYPTION_KEY"])


def encrypt(text):
    return None if text is None else fernet.encrypt(text.encode()).decode()


def decrypt(text):
    return None if text is None else fernet.decrypt(text.encode()).decode()


def decrypt_incident(row):
    return row | {"victim_name": decrypt(row["victim_name"]), "description": decrypt(row["description"])}
