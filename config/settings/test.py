from . import *

DEBUG = False

# Deterministic SECRET_KEY so hash_otp is reproducible within a test run.
SECRET_KEY = "test-secret-key-not-for-production-use-only"

ALLOWED_HOSTS = ["testserver", "localhost", "127.0.0.1"]

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": "test_db",
        "USER": "test_user",
        "PASSWORD": "test_pass",
        "HOST": "127.0.0.1",
        "PORT": "5433",
        "TEST": {"NAME": "test_db_autotest"},
    }
}

# REAL Redis required: verify_registration_otp uses get_redis_connection("default").lock(...)
# and cache.ttl(). fakeredis does not implement blocking_timeout faithfully.
CACHES = {
    "default": {
        "BACKEND": "django_redis.cache.RedisCache",
        "LOCATION": "redis://127.0.0.1:6380/0",
        "OPTIONS": {"CLIENT_CLASS": "django_redis.client.DefaultClient"},
        "TIMEOUT": 300,
        "KEY_PREFIX": "test",
    }
}

CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True

REST_FRAMEWORK = {
    **REST_FRAMEWORK,  # noqa: F405
    "EXCEPTION_HANDLER": "app.apis.exceptions.custom_exception_handler",
    # Explicit rates so throttling tests are deterministic.
    # PublicThrottle hardcodes rate="10/minute"; AnonRateThrottle reads "anon".
    "DEFAULT_THROTTLE_CLASSES": [
            "app.apis.throttle.PublicThrottle",
        ],
}