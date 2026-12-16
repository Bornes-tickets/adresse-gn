# COPIE DE REFERENCE du fichier /srv/viago/app/config/settings_viago_vps.py (VPS viago-vps).
# Ce fichier n'est PAS deploye par deploy-routing.ps1 : il vit uniquement sur le serveur.
# Il ne contient aucun secret (tout vient de l'environnement /etc/viago/viago.env).
# Si tu le modifies ici, recopie-le a la main sur le serveur puis redemarre le service :
#   scp infra/deploy/vps/settings_viago_vps.py root@100.84.218.20:/srv/viago/app/config/settings_viago_vps.py
#   ssh root@100.84.218.20 "systemctl restart viago-routing && systemctl is-active viago-routing"
# Tout nouveau taux de limitation (throttle_scope) doit etre ajoute dans DEFAULT_THROTTLE_RATES :
# sans lui, la vue repond 500 (erreur de configuration) sans rien ecrire dans le journal.
import os
import re
from django.core.exceptions import ImproperlyConfigured

DEBUG = False
ROOT_URLCONF = "config.urls_viago_staging"

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "")
VIAGO_STAGING_BEARER_TOKEN = os.environ.get(
    "VIAGO_STAGING_BEARER_TOKEN", ""
)

if len(SECRET_KEY) < 48:
    raise ImproperlyConfigured("Invalid Django secret")

if len(VIAGO_STAGING_BEARER_TOKEN) < 48:
    raise ImproperlyConfigured("Invalid API token")

ALLOWED_HOSTS = [
    x.strip().lower()
    for x in os.environ.get(
        "VIAGO_VPS_ALLOWED_HOSTS", ""
    ).split(",")
    if x.strip()
]

if not ALLOWED_HOSTS or any(
    not re.fullmatch(r"[a-z0-9.-]+", host)
    for host in ALLOWED_HOSTS
):
    raise ImproperlyConfigured("Invalid allowed hosts")

INSTALLED_APPS = [
    "django.contrib.staticfiles",
    "corsheaders",
    "rest_framework",
    "drf_spectacular",
    "addresses",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.dummy",
    },
    "viago_routing": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": "viago_routing",
        "USER": "viagoapi",
        "PASSWORD": "",
        "HOST": "",
        "PORT": "",
        "CONN_MAX_AGE": 0,
        "ATOMIC_REQUESTS": False,
        "OPTIONS": {
            "connect_timeout": 5,
            "options": (
                "-c default_transaction_read_only=on "
                "-c statement_timeout=30000"
            ),
        },
    },
}

REST_FRAMEWORK = {
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
    ],
    "DEFAULT_PARSER_CLASSES": [
        "rest_framework.parsers.JSONParser",
    ],
    # Par utilisateur (empreinte X-Viago-Client envoyee par le serveur web), pas par adresse IP.
    "DEFAULT_THROTTLE_RATES": {
        "viago_staging_route": "120/min",
        "viago_traffic_probe": "60/min",
        "viago_traffic_map": "60/min",
    },
    "UNAUTHENTICATED_USER": None,
}

USE_TZ = True
TIME_ZONE = "UTC"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

CORS_ALLOW_ALL_ORIGINS = False
CORS_ALLOWED_ORIGINS = []

SECURE_SSL_REDIRECT = True
SECURE_PROXY_SSL_HEADER = (
    "HTTP_X_FORWARDED_PROTO", "https"
)
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = 0
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
