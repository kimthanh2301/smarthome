# -*- encoding: utf-8 -*-
"""
Copyright (c) 2019 - present AppSeed.us
"""

from django.db import models
from django.contrib.auth.models import User


class AutomationSettings(models.Model):
    """Cài đặt kịch bản tự động - 2 điều kiện cảm biến → bật relay"""

    CONDITION_ANY = 'ANY'
    CONDITION_ALL = 'ALL'
    CONDITION_CHOICES = [
        (CONDITION_ANY, 'Bất kỳ điều kiện nào (OR)'),
        (CONDITION_ALL, 'Tất cả điều kiện (AND)'),
    ]
    OP_CHOICES = [
        ('gt',  '>'),
        ('gte', '>='),
        ('lt',  '<'),
        ('lte', '<='),
        ('eq',  '=='),
    ]

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='automation_settings')
    is_active = models.BooleanField(default=False)

    # Điều kiện 1
    cond1_enabled = models.BooleanField(default=True)
    cond1_sensor   = models.CharField(max_length=10, blank=True, default='v5')  # device_code cảm biến
    cond1_op       = models.CharField(max_length=3, choices=OP_CHOICES, default='gt')
    cond1_value    = models.FloatField(default=300)

    # Điều kiện 2
    cond2_enabled = models.BooleanField(default=True)
    cond2_sensor   = models.CharField(max_length=10, blank=True, default='v4')
    cond2_op       = models.CharField(max_length=3, choices=OP_CHOICES, default='gt')
    cond2_value    = models.FloatField(default=0)

    # Điều kiện 3 (nhiệt độ)
    cond3_enabled = models.BooleanField(default=False)
    cond3_sensor   = models.CharField(max_length=10, blank=True, default='v7')
    cond3_op       = models.CharField(max_length=3, choices=OP_CHOICES, default='gt')
    cond3_value    = models.FloatField(default=35)

    # Điều kiện 4 (chuyển động / PIR)
    cond4_enabled = models.BooleanField(default=False)
    cond4_sensor   = models.CharField(max_length=10, blank=True, default='v1')
    cond4_op       = models.CharField(max_length=3, choices=OP_CHOICES, default='gt')
    cond4_value    = models.FloatField(default=0)

    # Quan hệ giữa 2 điều kiện
    condition_op = models.CharField(max_length=3, choices=CONDITION_CHOICES, default=CONDITION_ANY)

    # Hành động riêng cho từng điều kiện (relay codes phân cách bằng dấu phẩy)
    cond1_action_codes = models.CharField(max_length=200, default='', blank=True)  # Gas → tất cả relay
    cond2_action_codes = models.CharField(max_length=200, default='', blank=True)  # Lửa → tất cả relay
    cond3_action_codes = models.CharField(max_length=200, default='', blank=True)  # Nhiệt/Ẩm → quạt
    cond4_action_codes = models.CharField(max_length=200, default='', blank=True)  # PIR → đèn

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Cài đặt kịch bản'

    def get_action_codes_for(self, cond_num):
        raw = getattr(self, f'cond{cond_num}_action_codes', '')
        return [c.strip() for c in raw.split(',') if c.strip()]

    def __str__(self):
        return f"Automation [{self.user.username}] - {'ON' if self.is_active else 'OFF'}"

