"""
MQTT Client for Smart Home
"""
import json
import logging
import paho.mqtt.client as mqtt

logger = logging.getLogger(__name__)

MQTT_BROKER = '103.252.136.76'
MQTT_PORT = 1883
MQTT_KEEPALIVE = 60
MQTT_USERNAME = None
MQTT_PASSWORD = None

TOPIC_RECEIVER_PATTERN = 'apikey/+/receiver/+'
TOPIC_FACE_PATTERN = 'apikey/+/face'


class MQTTClient:
    _instance = None
    LOG_INTERVAL_SECONDS = 300
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        if self._initialized:
            return
        
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        self.connected = False
        self._api_key_cache = {}
        self._last_log_time = {}
        self._setup_callbacks()
        self._initialized = True
    
    def _round_sensor_value(self, value, decimals=1):
        try:
            rounded = round(float(value), decimals)
            # Trả về int nếu là số nguyên (PIR=1.0→1, Fire=1.0→1)
            return int(rounded) if rounded == int(rounded) else rounded
        except (ValueError, TypeError):
            return value
    
    def _should_log_sensor(self, device_id):
        from django.utils import timezone
        
        now = timezone.now()
        last_log = self._last_log_time.get(device_id)
        
        if last_log is None:
            self._last_log_time[device_id] = now
            return True
        
        time_diff = (now - last_log).total_seconds()
        if time_diff >= self.LOG_INTERVAL_SECONDS:
            self._last_log_time[device_id] = now
            return True
        
        return False
    
    def _setup_callbacks(self):
        self.client.on_connect = self._on_connect
        self.client.on_disconnect = self._on_disconnect
        self.client.on_message = self._on_message
    
    def _on_connect(self, client, userdata, flags, reason_code, properties):
        if reason_code == 0:
            logger.info(f"Connected to MQTT Broker: {MQTT_BROKER}:{MQTT_PORT}")
            self.connected = True
            self.client.subscribe(TOPIC_RECEIVER_PATTERN)
            self.client.subscribe(TOPIC_FACE_PATTERN)
        else:
            logger.error(f"Failed to connect, return code {reason_code}")
            self.connected = False
    
    def _on_disconnect(self, client, userdata, flags, reason_code, properties):
        logger.warning(f"Disconnected from MQTT Broker. Reason: {reason_code}")
        self.connected = False
    
    def _get_user_by_api_key(self, api_key):
        if api_key in self._api_key_cache:
            return self._api_key_cache[api_key]
        
        try:
            from customers.models import Profile
            profile = Profile.objects.select_related('user').filter(api_key=api_key).first()
            if profile:
                self._api_key_cache[api_key] = profile.user
                return profile.user
        except Exception as e:
            logger.error(f"Error getting user by api_key: {e}")
        
        return None
    
    def _parse_topic(self, topic):
        parts = topic.split('/')
        if len(parts) >= 4 and parts[0] == 'apikey':
            return {
                'api_key': parts[1],
                'action': parts[2],
                'device_code': parts[3] if len(parts) > 3 else None
            }
        elif len(parts) == 3 and parts[0] == 'apikey':
            return {
                'api_key': parts[1],
                'action': parts[2],
                'device_code': None
            }
        return None
    
    def _on_message(self, client, userdata, msg):
        try:
            topic = msg.topic
            payload = msg.payload.decode('utf-8')
            
            logger.info(f"Received [{topic}]: {payload}")
            
            topic_info = self._parse_topic(topic)
            if not topic_info:
                return
            
            user = self._get_user_by_api_key(topic_info['api_key'])
            if not user:
                return
            
            try:
                data = json.loads(payload)
            except json.JSONDecodeError:
                data = {'value': payload}
            
            action = topic_info['action']
            device_code = topic_info['device_code']
            
            if action == 'receiver':
                self._handle_receiver(user, device_code, data)
            elif action == 'face':
                self._handle_face_event(user, data)
                
        except Exception as e:
            logger.error(f"Error processing message: {e}")
    
    def _handle_receiver(self, user, device_code, data):
        try:
            from devices.models import Device, SensorLog
            
            if not device_code:
                return
            
            device = Device.objects.filter(
                device_code=device_code,
                user=user
            ).first()
            
            if not device:
                return
            
            value = data.get('value')
            status = data.get('status')

            # Relay: ESP32 gửi {"value":"on","status":"on"} hoặc chỉ {"status":"on"}
            # Ưu tiên field status, fallback sang value nếu device là relay
            relay_raw = status if status is not None else (value if device.device_type == Device.TYPE_RELAY else None)

            if relay_raw is not None and device.device_type == Device.TYPE_RELAY:
                is_on = str(relay_raw).lower() in ('on', '1', 'true')
                new_val = '1' if is_on else '0'
                if device.value != new_val:  # chỉ lưu + bắn WS khi thực sự thay đổi
                    device.value = new_val
                    device.save()
                    self._send_ws_device_update(user.id, device_code, is_on, device.name)
                    logger.info(f"[Relay] {device_code} ({device.name}): {'BẬT' if is_on else 'TẮT'} (hardware sync)")
            
            if device.device_type == Device.TYPE_SENSOR and value is not None:
                from django.utils import timezone
                
                rounded_value = self._round_sensor_value(value, decimals=1)
                device.value = str(rounded_value)
                device.save()
                
                if device.enable_logging and self._should_log_sensor(device.id):
                    SensorLog.objects.create(
                        device=device,
                        value=float(rounded_value),
                        timestamp=timezone.now()
                    )
                
                self._send_ws_sensor_update(user.id, device_code, rounded_value, device.name, device.unit)
                self._check_automation(user)
                    
        except Exception as e:
            logger.error(f"Error in _handle_receiver: {e}")
    
    def _check_automation(self, user):
        """Kiểm tra kịch bản tự động và thực thi nếu điều kiện thỏa"""
        try:
            from app.models import AutomationSettings
            from devices.models import Device
            from customers.models import Profile

            settings = AutomationSettings.objects.filter(user=user, is_active=True).first()
            if not settings:
                logger.debug(f"[Automation] Bỏ qua: is_active=False hoặc chưa cài đặt cho {user.username}")
                return

            logger.debug(f"[Automation] Bắt đầu kiểm tra cho user={user.username}")

            OP_MAP = {
                'gt':  lambda v, t: v > t,
                'gte': lambda v, t: v >= t,
                'lt':  lambda v, t: v < t,
                'lte': lambda v, t: v <= t,
                'eq':  lambda v, t: v == t,
            }

            def eval_condition(sensor_code, op, threshold, enabled):
                if not enabled or not sensor_code:
                    return None
                device = Device.objects.filter(
                    user=user, device_code=sensor_code, device_type=Device.TYPE_SENSOR
                ).first()
                if not device:
                    logger.warning(f"[Automation] Không tìm thấy sensor {sensor_code}")
                    return None
                try:
                    val = float(device.value)
                except (ValueError, TypeError):
                    logger.warning(f"[Automation] Giá trị không hợp lệ: {device.value!r}")
                    return None
                fn = OP_MAP.get(op)
                result = fn(val, threshold) if fn else None
                logger.info(f"[Automation] Cảm biến {sensor_code}: {val} {op} {threshold} → {result}")
                return result

            # Lấy API key của user
            profile = Profile.objects.filter(user=user).first()
            if not profile:
                return
            api_key = profile.api_key

            def trigger_relays(codes_str, label):
                for code in [c.strip() for c in codes_str.split(',') if c.strip()]:
                    device = Device.objects.filter(
                        user=user, device_code=code, device_type=Device.TYPE_RELAY
                    ).first()
                    if device:
                        # Luôn gửi lệnh bật (không check is_on để đảm bảo relay thực tế được bật)
                        self.control_device(api_key, code, 'on')
                        device.value = '1'
                        device.save()
                        self._send_ws_device_update(user.id, code, True, device.name)
                        logger.info(f"[Automation] {label} → Bật relay {code} ({device.name})")

            # Mỗi điều kiện độc lập - chỉ bật relay khi điều kiện đúng, sai thì bỏ qua
            cond_defs = [
                (settings.cond1_sensor, settings.cond1_op, settings.cond1_value, settings.cond1_enabled, settings.cond1_action_codes, 'Cond1-Gas'),
                (settings.cond2_sensor, settings.cond2_op, settings.cond2_value, settings.cond2_enabled, settings.cond2_action_codes, 'Cond2-Fire'),
                (settings.cond3_sensor, settings.cond3_op, settings.cond3_value, settings.cond3_enabled, settings.cond3_action_codes, 'Cond3-Temp'),
                (settings.cond4_sensor, settings.cond4_op, settings.cond4_value, settings.cond4_enabled, settings.cond4_action_codes, 'Cond4-PIR'),
            ]
            for sensor_code, op, threshold, enabled, action_codes, label in cond_defs:
                result = eval_condition(sensor_code, op, threshold, enabled)
                if result is True:
                    trigger_relays(action_codes, label)

        except Exception as e:
            logger.error(f"Error in _check_automation: {e}")

    def _send_ws_device_update(self, user_id, device_code, status, name=''):
        try:
            from app.consumers import send_device_update_to_websocket
            send_device_update_to_websocket(user_id, device_code, status, name)
            logger.debug(f"[WS] Gửi device_update: {device_code} → {'ON' if status else 'OFF'}")
        except Exception as e:
            logger.error(f"[WS] Lỗi gửi device_update {device_code}: {e}")
    
    def _send_ws_sensor_update(self, user_id, device_code, value, name='', unit=''):
        try:
            from app.consumers import send_sensor_update_to_websocket
            send_sensor_update_to_websocket(user_id, device_code, value, name, unit)
            logger.debug(f"[WS] Gửi sensor_update: {device_code} = {value} {unit}")
        except Exception as e:
            logger.error(f"[WS] Lỗi gửi sensor_update {device_code}: {e}")
    
    def _handle_face_event(self, user, data):
        try:
            detected = data.get('detected', False)
            user_code = data.get('user_code')
            confidence = data.get('confidence', 0)
            logger.info(f"Face event - Detected: {detected}, User: {user_code}, Confidence: {confidence}")
        except Exception as e:
            logger.error(f"Error handling face event: {e}")
    
    def connect(self):
        try:
            if MQTT_USERNAME and MQTT_PASSWORD:
                self.client.username_pw_set(MQTT_USERNAME, MQTT_PASSWORD)
            
            logger.info(f"Connecting to MQTT Broker: {MQTT_BROKER}:{MQTT_PORT}")
            self.client.connect(MQTT_BROKER, MQTT_PORT, MQTT_KEEPALIVE)
            return True
        except Exception as e:
            logger.error(f"Failed to connect to MQTT: {e}")
            return False
    
    def disconnect(self):
        self.client.disconnect()
        self.connected = False
    
    def start_loop(self):
        self.client.loop_start()
    
    def stop_loop(self):
        self.client.loop_stop()
    
    def publish(self, topic, payload, qos=1, retain=False):
        try:
            if isinstance(payload, dict):
                payload = json.dumps(payload)
            
            result = self.client.publish(topic, payload, qos=qos, retain=retain)
            if result.rc == mqtt.MQTT_ERR_SUCCESS:
                logger.info(f"Published [{topic}]: {payload}")
                return True
            else:
                logger.error(f"Failed to publish: {result.rc}")
                return False
        except Exception as e:
            logger.error(f"Error publishing message: {e}")
            return False
    
    def control_device(self, api_key, device_code, value):
        topic = f"apikey/{api_key}/control/{device_code}"
        payload = {'value': value}
        return self.publish(topic, payload)
    
    def send_face_event(self, api_key, detected, user_code=None, confidence=0):
        topic = f"apikey/{api_key}/face"
        payload = {
            'detected': detected,
            'user_code': user_code,
            'confidence': confidence,
        }
        return self.publish(topic, payload)
    
    def clear_api_key_cache(self):
        self._api_key_cache.clear()


mqtt_client = MQTTClient()


def get_mqtt_client():
    return mqtt_client
