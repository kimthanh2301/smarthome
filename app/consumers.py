"""
WebSocket Consumer for Smart Home Dashboard
Realtime updates for devices and sensors
"""
import json
import logging
from channels.generic.websocket import AsyncWebsocketConsumer
from channels.db import database_sync_to_async
from asgiref.sync import sync_to_async

logger = logging.getLogger(__name__)


class DashboardConsumer(AsyncWebsocketConsumer):
    """WebSocket consumer for dashboard realtime updates"""
    
    async def connect(self):
        """Handle WebSocket connection"""
        self.user = self.scope.get('user')

        # Hỗ trợ Flutter: token qua query string ?token=<key>
        if not self.user or not self.user.is_authenticated:
            self.user = await self._get_token_user_dash()

        if not self.user or not self.user.is_authenticated:
            await self.close()
            return

        # Join user-specific group
        self.group_name = f'dashboard_{self.user.id}'

        await self.channel_layer.group_add(
            self.group_name,
            self.channel_name
        )

        await self.accept()
        logger.info(f"WebSocket connected: {self.user.username}")
        await self.send_initial_data()

    @database_sync_to_async
    def _get_token_user_dash(self):
        try:
            from urllib.parse import parse_qs
            qs = parse_qs(self.scope.get('query_string', b'').decode())
            token_key = qs.get('token', [None])[0]
            if not token_key:
                return None
            from rest_framework.authtoken.models import Token
            token = Token.objects.select_related('user').get(key=token_key)
            return token.user
        except Exception:
            return None
    
    async def disconnect(self, close_code):
        """Handle WebSocket disconnection"""
        if hasattr(self, 'group_name'):
            await self.channel_layer.group_discard(
                self.group_name,
                self.channel_name
            )
        logger.info(f"WebSocket disconnected: {close_code}")
    
    async def receive(self, text_data):
        """Handle incoming WebSocket messages"""
        try:
            data = json.loads(text_data)
            action = data.get('action')
            
            if action == 'control_device':
                await self.handle_control_device(data)
            elif action == 'get_devices':
                await self.send_initial_data()
                
        except json.JSONDecodeError:
            logger.error("Invalid JSON received")
    
    async def handle_control_device(self, data):
        """Handle device control from WebSocket"""
        device_code = data.get('device_code')
        value = data.get('value')
        
        if not device_code or value is None:
            return
        
        # Update device in database
        device = await self.update_device_status(device_code, value)
        
        if device:
            # Send MQTT command
            await self.send_mqtt_command(device_code, value)
            
            # Broadcast to group
            await self.channel_layer.group_send(
                self.group_name,
                {
                    'type': 'device_update',
                    'device_code': device_code,
                    'status': value,
                    'name': device['name'],
                }
            )
    
    @database_sync_to_async
    def update_device_status(self, device_code, value):
        """Update device status in database"""
        try:
            from devices.models import Device
            device = Device.objects.filter(
                device_code=device_code,
                user=self.user
            ).first()
            
            if device and device.device_type == Device.TYPE_RELAY:
                device.is_on = str(value).lower() in ('on', '1', 'true')
                device.save()
                return {'name': device.name, 'status': device.is_on, 'device_code': device.device_code}
        except Exception as e:
            logger.error(f"Error updating device: {e}")
        return None
    
    async def send_mqtt_command(self, device_code, value):
        """Send MQTT command to device"""
        try:
            from mqtt.mqtt_client import get_mqtt_client
            from customers.models import Profile
            
            profile = await database_sync_to_async(
                lambda: Profile.objects.filter(user=self.user).first()
            )()
            
            if profile and profile.api_key:
                client = get_mqtt_client()
                if client.connected:
                    client.control_device(profile.api_key, device_code, value)
        except Exception as e:
            logger.error(f"Error sending MQTT: {e}")
    
    @database_sync_to_async
    def get_devices_data(self):
        """Get all devices for user"""
        from devices.models import Device, SensorLog
        from django.utils import timezone
        
        devices = Device.objects.filter(
            user=self.user
        ).order_by('device_code')
        
        result = {
            'relays': [],
            'sensors': []
        }
        
        for device in devices:
            device_data = {
                'id': device.id,
                'device_code': device.device_code,
                'name': device.name,
                'status': device.is_on,
            }
            
            if device.device_type == Device.TYPE_RELAY:
                result['relays'].append(device_data)
            else:
                # Get latest sensor value
                latest_log = SensorLog.objects.filter(
                    device=device
                ).order_by('-timestamp').first()
                
                device_data['value'] = latest_log.value if latest_log else device.value
                device_data['unit'] = device.unit or ''
                device_data['last_update'] = latest_log.timestamp.strftime('%H:%M %d/%m/%Y') if latest_log else ''
                result['sensors'].append(device_data)
        
        return result
    
    async def send_initial_data(self):
        """Send initial device data to client"""
        from django.utils import timezone
        
        devices = await self.get_devices_data()
        
        await self.send(text_data=json.dumps({
            'type': 'initial_data',
            'devices': devices,
            'timestamp': timezone.now().strftime('%H:%M %d/%m/%Y'),
        }))
    
    # Event handlers for group messages
    async def device_update(self, event):
        """Handle device update event"""
        from django.utils import timezone
        
        await self.send(text_data=json.dumps({
            'type': 'device_update',
            'device_code': event['device_code'],
            'status': event['status'],
            'name': event.get('name', ''),
            'timestamp': timezone.now().strftime('%H:%M %d/%m/%Y'),
        }))
    
    async def sensor_update(self, event):
        """Handle sensor update event"""
        from django.utils import timezone
        
        await self.send(text_data=json.dumps({
            'type': 'sensor_update',
            'device_code': event['device_code'],
            'value': event['value'],
            'name': event.get('name', ''),
            'unit': event.get('unit', ''),
            'timestamp': timezone.now().strftime('%H:%M %d/%m/%Y'),
        }))


# Helper function to send updates from MQTT
def send_device_update_to_websocket(user_id, device_code, status, name=''):
    """Send device update to WebSocket from anywhere"""
    from channels.layers import get_channel_layer
    from asgiref.sync import async_to_sync
    
    try:
        channel_layer = get_channel_layer()
        group_name = f'dashboard_{user_id}'
        
        async_to_sync(channel_layer.group_send)(
            group_name,
            {
                'type': 'device_update',
                'device_code': device_code,
                'status': status,
                'name': name,
            }
        )
    except Exception as e:
        logger.error(f"[WS] send_device_update_to_websocket error: {e}")


def send_sensor_update_to_websocket(user_id, device_code, value, name='', unit=''):
    """Send sensor update to WebSocket from anywhere"""
    from channels.layers import get_channel_layer
    from asgiref.sync import async_to_sync
    
    try:
        channel_layer = get_channel_layer()
        group_name = f'dashboard_{user_id}'
        
        async_to_sync(channel_layer.group_send)(
            group_name,
            {
                'type': 'sensor_update',
                'device_code': device_code,
                'value': value,
                'name': name,
                'unit': unit,
            }
        )
    except Exception as e:
        logger.error(f"[WS] send_sensor_update_to_websocket error: {e}")


# ============================================================
# Camera WebSocket Consumer - stream JPEG frames từ MQTT cam
# Broadcaster chạy NGẦM liên tục (không dừng khi WS disconnect)
# ============================================================

import asyncio as _asyncio

# {user_id: payload_dict} - frame mới nhất broadcaster ghi, consumer đọc
_latest_frames: dict = {}
# {user_id: bool} - broadcaster có đang chạy không
_broadcaster_running: dict = {}


class CameraConsumer(AsyncWebsocketConsumer):
    """
    Browser kết nối ws/camera/:
    - Broadcaster thread chạy ngầm, ghi frame mới nhất vào _latest_frames[uid]
    - Consumer async task poll _latest_frames[uid] và push xuống browser
    - Disconnect KHÔNG dừng broadcaster
    """

    async def connect(self):
        self.user = self.scope.get('user')
        # Hỗ trợ Flutter: token qua query string ?token=<key>
        if not self.user or not self.user.is_authenticated:
            self.user = await self._get_token_user()
        if not self.user or not self.user.is_authenticated:
            await self.close()
            return

        self.uid = self.user.id
        await self.accept()
        logger.info(f"[CameraWS] Connected: {self.user.username}")

        # Khởi động broadcaster nếu chưa chạy (sẽ chạy mãi)
        if not _broadcaster_running.get(self.uid):
            api_key = await self._get_api_key()
            if api_key:
                loop = _asyncio.get_event_loop()
                loop.run_in_executor(None, _start_camera_broadcaster, self.uid, api_key)

        # Async task gửi frame xuống browser
        self._sender = _asyncio.ensure_future(self._frame_sender())

    async def disconnect(self, close_code):
        # Không dừng broadcaster – nó tiếp tục chạy ngầm
        if hasattr(self, '_sender'):
            self._sender.cancel()
        logger.info(f"[CameraWS] Disconnected: uid={self.uid} code={close_code}")

    async def receive(self, text_data=None, bytes_data=None):
        pass

    async def _frame_sender(self):
        """Async loop: đọc frame mới nhất từ _latest_frames → gửi WebSocket"""
        last_img_hash = None
        while True:
            await _asyncio.sleep(0.15)   # poll ~6-7 lần/s
            payload = _latest_frames.get(self.uid)
            if not payload:
                continue
            # Chỉ gửi khi có frame mới (so sánh bằng fps+recognized để tránh gửi trùng)
            img_id = id(payload)
            if img_id == last_img_hash:
                continue
            last_img_hash = img_id
            try:
                await self.send(text_data=json.dumps(payload))
            except Exception:
                break

    @database_sync_to_async
    def _get_api_key(self):
        from customers.models import Profile
        profile = Profile.objects.filter(user=self.user).first()
        return profile.api_key if profile else None

    @database_sync_to_async
    def _get_token_user(self):
        """Lấy user từ ?token=<key> trong query string (cho Flutter)"""
        try:
            from urllib.parse import parse_qs
            qs = parse_qs(self.scope.get('query_string', b'').decode())
            token_key = qs.get('token', [None])[0]
            if not token_key:
                return None
            from rest_framework.authtoken.models import Token
            token = Token.objects.select_related('user').get(key=token_key)
            return token.user
        except Exception:
            return None


# ── Broadcaster – chạy trong thread, không bao giờ dừng ──────

def _start_camera_broadcaster(user_id, api_key):
    """
    Thread chạy ngầm mãi mãi:
    MQTTCameraStream → InsightFace mỗi 3 frame → encode JPEG → _latest_frames[user_id]
    """
    global _broadcaster_running

    if _broadcaster_running.get(user_id):
        return   # đã có thread rồi

    _broadcaster_running[user_id] = True
    logger.info(f"[CameraWS] Broadcaster started (permanent) for user_id={user_id}")

    import time, base64
    import cv2
    from face_recognition.camera_stream import MQTTCameraStream
    import face_recognition.face_utils as _fu

    try:
        import django.db
        django.db.close_old_connections()
    except Exception:
        pass

    # Load face DB
    if not _fu.face_database:
        try:
            _fu.load_face_database_from_db()
            logger.info(f"[CameraWS] Loaded face DB: {len(_fu.face_database)} người")
        except Exception as e:
            logger.error(f"[CameraWS] Load face DB error: {e}")

    camera = MQTTCameraStream.get_instance(api_key)
    if not camera.running:
        camera.start()

    frame_idx = 0
    last_output = None
    SKIP_RECOG = 3
    TARGET_FPS = 0.25   # ~4 FPS

    try:
        while True:   # chạy mãi mãi
            t0 = time.time()

            with camera._frame_lock:
                frame = camera.last_frame
                if frame is not None:
                    frame = frame.copy()

            if frame is None:
                time.sleep(0.05)
                continue

            frame_idx += 1
            recognized_list = []

            if frame_idx % SKIP_RECOG == 0 or last_output is None:
                try:
                    out, recognized_list = _fu.process_frame(frame, _fu.face_database)
                    last_output = out
                except Exception as err:
                    logger.debug(f"[CameraWS] process_frame error: {err}")
                    last_output = frame

            output = last_output if last_output is not None else frame

            ok, buf = cv2.imencode('.jpg', output, [cv2.IMWRITE_JPEG_QUALITY, 90])
            if not ok:
                time.sleep(0.05)
                continue
            b64 = base64.b64encode(buf.tobytes()).decode('ascii')

            elapsed_proc = time.time() - t0
            real_fps = 1.0 / max(elapsed_proc, 0.01)

            payload = {
                'type': 'frame',
                'image': b64,
                'fps': round(min(real_fps, 30), 1),
            }
            if recognized_list:
                payload['recognized'] = recognized_list

            # Ghi frame mới nhất (consumer đọc async)
            _latest_frames[user_id] = payload

            elapsed = time.time() - t0
            time.sleep(max(0, TARGET_FPS - elapsed))

    except Exception as e:
        logger.error(f"[CameraWS] Broadcaster crashed: {e}")
    finally:
        _broadcaster_running[user_id] = False
        logger.warning(f"[CameraWS] Broadcaster stopped for user_id={user_id}")


def start_all_camera_broadcasters():
    """
    Gọi khi Django khởi động – start broadcaster cho tất cả user có api_key.
    Chạy trong thread riêng để không block startup.
    """
    import threading
    import time

    def _delayed_start():
        time.sleep(5)   # đợi Django + DB sẵn sàng
        try:
            import django.db
            django.db.close_old_connections()
            from customers.models import Profile
            profiles = Profile.objects.filter(
                api_key__isnull=False
            ).exclude(api_key='').select_related('user')
            for profile in profiles:
                if not _broadcaster_running.get(profile.user_id):
                    t = threading.Thread(
                        target=_start_camera_broadcaster,
                        args=(profile.user_id, profile.api_key),
                        daemon=True
                    )
                    t.start()
                    logger.info(f"[CameraWS] Auto-started broadcaster for {profile.user}")
        except Exception as e:
            logger.error(f"[CameraWS] Auto-start error: {e}")

    threading.Thread(target=_delayed_start, daemon=True).start()
