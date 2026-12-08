REST_FRAMEWORK = {
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "EXCEPTION_HANDLER": "app.apis.exceptions.custom_exception_handler",
    "DEFAULT_THROTTLE_CLASSES": [
        "app.apis.throttle.PublicThrottle",
    ],
}