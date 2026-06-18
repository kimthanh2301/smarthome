# -*- encoding: utf-8 -*-
"""
API URLs cho Flutter app
Base: /api/
"""

from django.urls import path
from . import views

urlpatterns = [
    # ── Auth ──────────────────────────────────────────────────
    path('auth/login/',              views.api_login,              name='api_login'),
    path('auth/logout/',             views.api_logout,             name='api_logout'),
    path('auth/profile/',            views.api_profile,            name='api_profile'),
    path('auth/api-key/regenerate/', views.api_regenerate_api_key, name='api_regenerate_api_key'),

    # ── Devices ───────────────────────────────────────────────
    path('devices/',                       views.api_devices_list,    name='api_devices_list'),
    path('devices/<int:device_id>/',       views.api_device_detail,   name='api_device_detail'),
    path('devices/<int:device_id>/toggle/',views.api_toggle_relay,    name='api_toggle_relay'),
    path('devices/chart/',                 views.api_chart_data,      name='api_chart_data'),
    path('devices/available-codes/',       views.api_available_codes, name='api_available_codes'),

    # ── Sensors ───────────────────────────────────────────────
    path('sensors/latest/', views.api_sensor_latest, name='api_sensor_latest'),

    # ── Automation ────────────────────────────────────────────
    path('automation/', views.api_automation, name='api_automation'),

    # ── Face Recognition ──────────────────────────────────────
    path('face/users/',                      views.api_face_users,        name='api_face_users'),
    path('face/users/<int:user_id>/',        views.api_face_user_detail,  name='api_face_user_detail'),
    path('face/users/<int:user_id>/upload/', views.api_face_upload_image, name='api_face_upload_image'),
    path('face/images/<int:image_id>/',      views.api_face_delete_image, name='api_face_delete_image'),
    path('face/logs/',                       views.api_face_logs,         name='api_face_logs'),
    path('face/reload/',                     views.api_face_reload_db,    name='api_face_reload_db'),

    # ── Camera ────────────────────────────────────────────────
    path('camera/status/', views.api_camera_status, name='api_camera_status'),
]
