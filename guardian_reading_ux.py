"""Customer reading meanings, independent of detection thresholds and certification."""
FIELDS = {
    'temperature': ('°C', 'temperature_sensor_ok', 'Reported air temperature. This reading alone cannot confirm fire or safety.', 'रिपोर्ट किया गया हवा का तापमान। अकेली यह रीडिंग आग या सुरक्षा की पुष्टि नहीं करती।'),
    'humidity': ('%RH', 'temperature_sensor_ok', 'Reported relative humidity. Review alongside temperature and device health.', 'रिपोर्ट की गई सापेक्ष नमी। तापमान और डिवाइस की स्थिति भी देखें।'),
    'smoke': ('index /100', 'smoke_sensor_ok', 'Signal index, not smoke concentration or a safety percentage. Review incidents for an alert.', 'यह सिग्नल इंडेक्स है, धुएँ की सांद्रता या सुरक्षा प्रतिशत नहीं। अलर्ट के लिए घटनाएँ देखें।'),
    'flame': ('state', 'flame_sensor_ok', 'Detection state only. Not detected does not establish that the room is safe.', 'केवल पहचान की स्थिति। पता न चलने का मतलब यह नहीं कि कमरा सुरक्षित है।'),
    'motion': ('state', None, 'Motion detection state reported by the device.', 'डिवाइस द्वारा रिपोर्ट की गई गतिविधि की स्थिति।'),
    'sos': ('state', None, 'Emergency button state reported by the device.', 'डिवाइस द्वारा रिपोर्ट की गई आपातकालीन बटन की स्थिति।'),
}

def describe(reading, values, diagnostics, fresh):
    result = {}
    for key, (unit, health, en, hi) in FIELDS.items():
        condition = 'UNKNOWN' if not fresh or not health or diagnostics.get(health) is None else 'REPORTED_OK' if diagnostics[health] else 'FAULT'
        if not fresh:
            en, hi = 'Data unavailable. Inspect the connection. Previous readings are not current.', 'डेटा उपलब्ध नहीं। कनेक्शन जाँचें। पिछली रीडिंग वर्तमान स्थिति नहीं है।'
        elif condition == 'FAULT':
            en, hi = 'Sensor fault reported. Arrange inspection; measurement unavailable.', 'सेंसर में खराबी की रिपोर्ट। जाँच करवाएँ; माप उपलब्ध नहीं।'
        result[key] = {'measurement': values.get(key), 'unit': unit, 'condition': condition,
            'calibration': 'NOT_CALIBRATED' if health else 'NOT_APPLICABLE',
            'calibration_basis': 'NO_VERIFIED_RECORD' if health else None,
            'updated_at': reading.get('timestamp'),
            'raw_input': reading.get('smoke_raw') if key == 'smoke' and fresh and condition != 'FAULT' else None,
            'interpretation': {'en': en, 'hi': hi}}
    return result
