# -*- encoding: utf-8 -*-
"""
Smart Home REST API – dùng cho Flutter app
Auth: Token-based (Authorization: Token <token>)
"""

import json
import base64
import logging
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST, require_GET
from django.http import JsonResponse
from django.utils import timezone
from functools import wraps

logger = logging.getLogger(__name__)


# ──────────────────────────────────────────────
#  Auth helpers
# ──────────────────────────────────────────────

def get_token_user(request):
    """Lấy user từ Authorization header: 'Token <key>'"""
    from rest_framework.authtoken.models import Token
    auth = request.META.get('HTTP_AUTHORIZATION', '')
    if auth.startswith('Token '):
        key = auth.split(' ', 1)[1].strip()
        try:
            token = Token.objects.select_related('user').get(key=key)
            return token.user
        except Token.DoesNotExist:
            pass
    return None


def api_login_required(view_func):
    """Decorator: trả 401 nếu chưa xác thực"""
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        user = get_token_user(request)
        if not user or not user.is_active:
            return JsonResponse({'success': False, 'error': 'Chưa xác thực'}, status=401)
        request.api_user = user
        return view_func(request, *args, **kwargs)
    return wrapper


def ok(data=None, **kwargs):
    payload = {'success': True}
    if data is not None:
        payload.update(data)
    payload.update(kwargs)
    return JsonResponse(payload)


def err(msg, status=400):
    return JsonResponse({'success': False, 'error': msg}, status=status)


# ──────────────────────────────────────────────
#  1. AUTHENTICATION
# ──────────────────────────────────────────────

@csrf_exempt
@require_POST
def api_login(request):
    """
    POST /api/auth/login/
    Body: {"username": "...", "password": "..."}
    Response: {"success": true, "token": "...", "user": {...}}
    """
    try:
        body = json.loads(request.body)
    except Exception:
        return err('Invalid JSON')

    username = body.get('username', '').strip()
    password = body.get('password', '')

    if not username or not password:
        return err('Thiếu username hoặc password')

    user = authenticate(request, username=username, password=password)
    if not user:
        return err('Sai tên đăng nhập hoặc mật khẩu', status=401)

    from rest_framework.authtoken.models import Token
    token, _ = Token.objects.get_or_create(user=user)

    from customers.models import Profile
    profile = Profile.objects.filter(user=user).first()

    return ok({
        'token': token.key,
        'user': {
            'id': user.id,
            'username': user.username,
            'email': user.email,
            'first_name': user.first_name,
            'last_name': user.last_name,
            'api_key': profile.api_key if profile else '',
            'avatar': request.build_absolute_uri(profile.avatar.url) if profile and profile.avatar else None,
        }
    })


@csrf_exempt
@api_login_required
def api_logout(request):
    """POST /api/auth/logout/"""
    from rest_framework.authtoken.models import Token
    Token.objects.filter(user=request.api_user).delete()
    return ok({'message': 'Đã đăng xuất'})


@csrf_exempt
@api_login_required
def api_profile(request):
    """
    GET  /api/auth/profile/  → lấy thông tin
    POST /api/auth/profile/  → cập nhật (first_name, last_name, email)
    """
    user = request.api_user
    from customers.models import Profile
    profile = Profile.objects.filter(user=user).first()

    if request.method == 'GET':
        return ok({
            'user': {
                'id': user.id,
                'username': user.username,
                'email': user.email,
                'first_name': user.first_name,
                'last_name': user.last_name,
                'api_key': profile.api_key if profile else '',
                'avatar': request.build_absolute_uri(profile.avatar.url) if profile and profile.avatar else None,
            }
        })

    # POST – cập nhật
    try:
        body = json.loads(request.body)
    except Exception:
        return err('Invalid JSON')

    if 'first_name' in body:
        user.first_name = body['first_name']
    if 'last_name' in body:
        user.last_name = body['last_name']
    if 'email' in body:
        user.email = body['email']
    user.save()
    return ok({'message': 'Đã cập nhật'})


@csrf_exempt
@api_login_required
def api_regenerate_api_key(request):
    """POST /api/auth/api-key/regenerate/ → tạo api_key mới"""
    from customers.models import Profile
    profile = Profile.objects.filter(user=request.api_user).first()
    if not profile:
        return err('Không tìm thấy profile')
    new_key = profile.generate_api_key()
    return ok({'api_key': new_key})


# ──────────────────────────────────────────────
#  2. DEVICES (Relay + Sensor)
# ──────────────────────────────────────────────

def _device_to_dict(device):
    return {
        'id': device.id,
        'device_code': device.device_code,
        'name': device.name,
        'type': device.device_type,  # 'relay' | 'sensor'
        'value': device.value,
        'is_on': device.is_on if device.device_type == 'relay' else None,
        'unit': device.unit or '',
        'is_online': device.is_online,
        'enable_logging': device.enable_logging,
        'updated_at': device.updated_at.isoformat(),
    }


@csrf_exempt
@api_login_required
def api_devices_list(request):
    """
    GET  /api/devices/        → danh sách tất cả thiết bị
    POST /api/devices/        → thêm thiết bị mới
      Body: {"name":"Đèn phòng","device_code":"v1","device_type":"relay","unit":""}
    """
    from devices.models import Device
    user = request.api_user

    if request.method == 'GET':
        devices = Device.objects.filter(user=user).order_by('device_code')
        relays  = [_device_to_dict(d) for d in devices if d.device_type == Device.TYPE_RELAY]
        sensors = [_device_to_dict(d) for d in devices if d.device_type == Device.TYPE_SENSOR]
        return ok({'relays': relays, 'sensors': sensors, 'total': devices.count()})

    # POST
    try:
        body = json.loads(request.body)
    except Exception:
        return err('Invalid JSON')

    name        = body.get('name', '').strip()
    device_code = body.get('device_code', '').strip()
    device_type = body.get('device_type', 'relay')
    unit        = body.get('unit', '')

    if not name or not device_code:
        return err('Thiếu name hoặc device_code')

    if Device.objects.filter(user=user, device_code=device_code).exists():
        return err(f'device_code {device_code} đã tồn tại')

    device = Device.objects.create(
        user=user, name=name, device_code=device_code,
        device_type=device_type, unit=unit
    )
    return ok({'device': _device_to_dict(device)}, status=201)


@csrf_exempt
@api_login_required
def api_device_detail(request, device_id):
    """
    GET    /api/devices/<id>/  → chi tiết
    PUT    /api/devices/<id>/  → sửa name/unit/enable_logging
    DELETE /api/devices/<id>/  → xóa
    """
    from devices.models import Device
    try:
        device = Device.objects.get(id=device_id, user=request.api_user)
    except Device.DoesNotExist:
        return err('Không tìm thấy thiết bị', status=404)

    if request.method == 'GET':
        return ok({'device': _device_to_dict(device)})

    if request.method == 'DELETE':
        device.delete()
        return ok({'message': 'Đã xóa'})

    # PUT
    try:
        body = json.loads(request.body)
    except Exception:
        return err('Invalid JSON')

    if 'name' in body:
        device.name = body['name']
    if 'unit' in body:
        device.unit = body['unit']
    if 'enable_logging' in body:
        device.enable_logging = bool(body['enable_logging'])
    device.save()
    return ok({'device': _device_to_dict(device)})


@csrf_exempt
@api_login_required
def api_toggle_relay(request, device_id):
    """
    POST /api/devices/<id>/toggle/
    Body: {"state": true}   → true=ON, false=OFF
    """
    from devices.models import Device
    from mqtt.mqtt_client import get_mqtt_client
    from customers.models import Profile

    try:
        device = Device.objects.get(id=device_id, user=request.api_user, device_type=Device.TYPE_RELAY)
    except Device.DoesNotExist:
        return err('Không tìm thấy relay', status=404)

    try:
        body = json.loads(request.body)
        state = bool(body.get('state', not device.is_on))
    except Exception:
        state = not device.is_on

    device.value = '1' if state else '0'
    device.save()

    # Gửi MQTT
    try:
        profile = Profile.objects.filter(user=request.api_user).first()
        if profile and profile.api_key:
            client = get_mqtt_client()
            if client.connected:
                client.control_device(profile.api_key, device.device_code, 'on' if state else 'off')
    except Exception as e:
        logger.error(f'[API] toggle MQTT error: {e}')

    return ok({'device_code': device.device_code, 'is_on': state, 'value': device.value})


@csrf_exempt
@api_login_required
def api_chart_data(request):
    """
    GET /api/devices/chart/?hours=12&device_code=v3
    """
    from devices.models import Device, SensorLog
    user = request.api_user
    hours       = int(request.GET.get('hours', 12))
    device_code = request.GET.get('device_code', None)

    sensors = Device.objects.filter(user=user, device_type=Device.TYPE_SENSOR, enable_logging=True)
    if device_code:
        sensors = sensors.filter(device_code=device_code)

    result = []
    for sensor in sensors:
        data = SensorLog.get_chart_data(sensor, hours=hours)
        result.append({
            'device_code': sensor.device_code,
            'name': sensor.name,
            'unit': sensor.unit or '',
            'data': data,
        })

    return ok({'charts': result})


# ──────────────────────────────────────────────
#  3. AUTOMATION SETTINGS
# ──────────────────────────────────────────────

@csrf_exempt
@api_login_required
def api_automation(request):
    """
    GET  /api/automation/   → lấy cài đặt
    POST /api/automation/   → lưu cài đặt
    """
    from app.models import AutomationSettings
    user = request.api_user
    settings_obj, _ = AutomationSettings.objects.get_or_create(user=user)

    if request.method == 'GET':
        data = {}
        for i in range(1, 5):
            data[f'cond{i}'] = {
                'enabled':      getattr(settings_obj, f'cond{i}_enabled'),
                'sensor_code':  getattr(settings_obj, f'cond{i}_sensor_code'),
                'operator':     getattr(settings_obj, f'cond{i}_operator'),
                'value':        getattr(settings_obj, f'cond{i}_value'),
                'action_codes': settings_obj.get_action_codes_for(i),
            }
        return ok({'automation': data, 'is_active': settings_obj.is_active})

    # POST
    try:
        body = json.loads(request.body)
    except Exception:
        return err('Invalid JSON')

    if 'is_active' in body:
        settings_obj.is_active = bool(body['is_active'])

    for i in range(1, 5):
        cond = body.get(f'cond{i}', {})
        if 'enabled' in cond:
            setattr(settings_obj, f'cond{i}_enabled', cond['enabled'])
        if 'sensor_code' in cond:
            setattr(settings_obj, f'cond{i}_sensor_code', cond['sensor_code'])
        if 'operator' in cond:
            setattr(settings_obj, f'cond{i}_operator', cond['operator'])
        if 'value' in cond:
            setattr(settings_obj, f'cond{i}_value', cond['value'])
        if 'action_codes' in cond:
            setattr(settings_obj, f'cond{i}_action_codes', ','.join(cond['action_codes']))

    settings_obj.save()
    return ok({'message': 'Đã lưu tự động hóa'})


# ──────────────────────────────────────────────
#  4. FACE RECOGNITION
# ──────────────────────────────────────────────

def _face_user_to_dict(fu, request=None):
    d = {
        'id': fu.id,
        'name': fu.name,
        'user_code': fu.user_code,
        'is_active': fu.is_active,
        'face_count': fu.face_images.count(),
        'created_at': fu.created_at.isoformat(),
    }
    # Ảnh đại diện đầu tiên
    first_img = fu.face_images.first()
    if first_img and request:
        try:
            import os
            from django.conf import settings as dj_settings
            rel = os.path.relpath(first_img.image_path, dj_settings.MEDIA_ROOT)
            d['avatar_url'] = request.build_absolute_uri(dj_settings.MEDIA_URL + rel)
        except Exception:
            d['avatar_url'] = None
    else:
        d['avatar_url'] = None
    return d


@csrf_exempt
@api_login_required
def api_face_users(request):
    """
    GET  /api/face/users/   → danh sách face users
    POST /api/face/users/   → thêm face user mới
      Body: {"name": "Nguyễn Văn A"}
    """
    from face_recognition.models import FaceUser
    user = request.api_user

    if request.method == 'GET':
        face_users = FaceUser.objects.filter(owner=user).prefetch_related('face_images')
        return ok({'users': [_face_user_to_dict(fu, request) for fu in face_users]})

    try:
        body = json.loads(request.body)
    except Exception:
        return err('Invalid JSON')

    name = body.get('name', '').strip()
    if not name:
        return err('Thiếu tên')

    import random, string
    user_code = 'USR' + ''.join(random.choices(string.digits, k=6))
    from face_recognition.models import FaceUser
    fu = FaceUser.objects.create(owner=user, name=name, user_code=user_code)
    return ok({'user': _face_user_to_dict(fu, request)}, status=201)


@csrf_exempt
@api_login_required
def api_face_user_detail(request, user_id):
    """
    GET    /api/face/users/<id>/  → chi tiết + danh sách ảnh
    DELETE /api/face/users/<id>/  → xóa
    """
    from face_recognition.models import FaceUser
    try:
        fu = FaceUser.objects.get(id=user_id, owner=request.api_user)
    except FaceUser.DoesNotExist:
        return err('Không tìm thấy', status=404)

    if request.method == 'DELETE':
        fu.delete()
        return ok({'message': 'Đã xóa'})

    # GET – kèm danh sách ảnh
    import os
    from django.conf import settings as dj_settings
    images = []
    for img in fu.face_images.all():
        try:
            rel = os.path.relpath(img.image_path, dj_settings.MEDIA_ROOT)
            url = request.build_absolute_uri(dj_settings.MEDIA_URL + rel)
        except Exception:
            url = None
        images.append({'id': img.id, 'url': url})

    data = _face_user_to_dict(fu, request)
    data['images'] = images
    return ok({'user': data})


@csrf_exempt
@api_login_required
def api_face_upload_image(request, user_id):
    """
    POST /api/face/users/<id>/upload/
    Body JSON: {"images": ["<base64_jpeg>", ...]}
    hoặc multipart form: field 'images' (multiple files)
    """
    from face_recognition.models import FaceUser
    import numpy as np
    import cv2

    try:
        fu = FaceUser.objects.get(id=user_id, owner=request.api_user)
    except FaceUser.DoesNotExist:
        return err('Không tìm thấy', status=404)

    images_data = []

    # Multipart upload
    if request.FILES:
        for f in request.FILES.getlist('images'):
            raw = f.read()
            nparr = np.frombuffer(raw, np.uint8)
            img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
            if img is not None:
                images_data.append(img)
    else:
        # JSON base64
        try:
            body = json.loads(request.body)
            for b64_str in body.get('images', []):
                # strip data URI prefix if present
                if ',' in b64_str:
                    b64_str = b64_str.split(',', 1)[1]
                raw = base64.b64decode(b64_str)
                nparr = np.frombuffer(raw, np.uint8)
                img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
                if img is not None:
                    images_data.append(img)
        except Exception as e:
            return err(f'Lỗi parse ảnh: {e}')

    if not images_data:
        return err('Không có ảnh hợp lệ')

    from face_recognition.face_utils import register_face_images
    result = register_face_images(fu, images_data)

    if not result.get('success'):
        return err(result.get('error', 'Lỗi đăng ký ảnh'))

    # Reload face DB
    try:
        from face_recognition.face_utils import load_face_database_from_db
        load_face_database_from_db()
    except Exception:
        pass

    return ok({
        'message': f'Đã thêm {result["saved"]} ảnh',
        'saved': result.get('saved', 0),
    })


@csrf_exempt
@api_login_required
def api_face_delete_image(request, image_id):
    """DELETE /api/face/images/<id>/"""
    from face_recognition.models import FaceImage
    try:
        img = FaceImage.objects.get(id=image_id, face_user__owner=request.api_user)
    except FaceImage.DoesNotExist:
        return err('Không tìm thấy', status=404)
    img.delete()
    return ok({'message': 'Đã xóa ảnh'})


@csrf_exempt
@api_login_required
def api_face_logs(request):
    """
    GET /api/face/logs/?date=2026-06-19&limit=50
    """
    from face_recognition.models import AttendanceLog
    user  = request.api_user
    limit = int(request.GET.get('limit', 50))
    date  = request.GET.get('date', None)

    logs = AttendanceLog.objects.filter(
        face_user__owner=user
    ).select_related('face_user').order_by('-timestamp')

    if date:
        from datetime import datetime
        try:
            d = datetime.strptime(date, '%Y-%m-%d').date()
            logs = logs.filter(timestamp__date=d)
        except ValueError:
            pass

    logs = logs[:limit]

    return ok({'logs': [
        {
            'id': log.id,
            'name': log.face_user.name,
            'user_code': log.face_user.user_code,
            'confidence': float(log.confidence),
            'event': log.event_type,
            'timestamp': log.timestamp.isoformat(),
        }
        for log in logs
    ]})


@csrf_exempt
@api_login_required
def api_face_reload_db(request):
    """POST /api/face/reload/ → reload face database"""
    try:
        from face_recognition.face_utils import load_face_database_from_db, face_database
        db = load_face_database_from_db()
        return ok({'message': f'Đã reload {len(db)} người'})
    except Exception as e:
        return err(str(e))


# ──────────────────────────────────────────────
#  5. CAMERA STATUS
# ──────────────────────────────────────────────

@csrf_exempt
@api_login_required
def api_camera_status(request):
    """GET /api/camera/status/ → trạng thái MQTT camera"""
    from customers.models import Profile
    from face_recognition.camera_stream import MQTTCameraStream

    profile = Profile.objects.filter(user=request.api_user).first()
    if not profile or not profile.api_key:
        return ok({'connected': False, 'fps': 0, 'topic': None})

    camera = MQTTCameraStream.get_instance(profile.api_key)
    status = camera.get_status()
    return ok({'status': status})


# ──────────────────────────────────────────────
#  6. SENSOR LOG / NOTIFICATION HISTORY
# ──────────────────────────────────────────────

@csrf_exempt
@api_login_required
def api_sensor_latest(request):
    """
    GET /api/sensors/latest/
    Trả về giá trị mới nhất của tất cả sensor
    """
    from devices.models import Device
    sensors = Device.objects.filter(
        user=request.api_user, device_type=Device.TYPE_SENSOR
    )
    return ok({'sensors': [_device_to_dict(s) for s in sensors]})


@csrf_exempt
@api_login_required
def api_available_codes(request):
    """GET /api/devices/available-codes/ → danh sách mã còn trống"""
    from devices.models import Device
    codes = Device.get_available_codes(request.api_user)
    return ok({'codes': codes})
