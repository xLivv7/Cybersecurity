"""Local development settings; only this environment loads .env."""

import os

from dotenv import load_dotenv

from ._audit import directory_from_environment
from ._env import hosts_from_environment, secret_key_from_environment
from ._turnstile import configuration
from .base import *  # noqa: F403
from .base import BASE_DIR

load_dotenv(BASE_DIR / ".env", override=False)
AUDIT_INTEGRITY_DIR = directory_from_environment(BASE_DIR)
CANARY_HTTP_TOKEN_URL = os.getenv("CANARY_HTTP_TOKEN_URL", "")
CANARY_ALLOWED_HOSTS = [
    host.strip().lower()
    for host in os.getenv("CANARY_ALLOWED_HOSTS", "").split(",")
    if host.strip()
]

SECRET_KEY = secret_key_from_environment()
DEBUG = True
ALLOW_DEMO_DATA = True
ALLOWED_HOSTS = hosts_from_environment("localhost,127.0.0.1,[::1]")
SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False
TURNSTILE_SITE_KEY, TURNSTILE_SECRET_KEY, TURNSTILE_ALLOWED_HOSTNAMES = configuration()
