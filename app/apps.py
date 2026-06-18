from django.apps import AppConfig


class AppConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'app'

    def ready(self):
        # Auto-start camera broadcaster cho tất cả user khi Django khởi động
        try:
            from .consumers import start_all_camera_broadcasters
            start_all_camera_broadcasters()
        except Exception:
            pass
