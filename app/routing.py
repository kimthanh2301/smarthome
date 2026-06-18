"""
WebSocket URL routing for Smart Home
"""
from django.urls import re_path
from . import consumers

websocket_urlpatterns = [
    re_path(r'ws/dashboard/$', consumers.DashboardConsumer.as_asgi()),
    re_path(r'ws/camera/$', consumers.CameraConsumer.as_asgi()),
]
