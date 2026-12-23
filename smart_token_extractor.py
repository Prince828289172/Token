import random
import string
import json
import time
import requests
import uuid
import base64
import io
import struct
import sys
import os
from flask import Flask, render_template_string, request, jsonify
import threading

# ===========================================
# CRYPTO CHECK
# ===========================================
try:
    from Crypto.Cipher import AES, PKCS1_v1_5
    from Crypto.PublicKey import RSA
    from Crypto.Random import get_random_bytes
except ImportError:
    print("Error: 'pycryptodome' module not found.")
    print("Run: pip install pycryptodome flask requests")
    sys.exit()

# ===========================================
# ORIGINAL CLASSES (UNCHANGED)
# ===========================================

class FacebookPasswordEncryptor:
    @staticmethod
    def get_public_key():
        try:
            url = 'https://b-graph.facebook.com/pwd_key_fetch'
            params = {
                'version': '2',
                'flow': 'CONTROLLER_INITIALIZATION',
                'method': 'GET',
                'fb_api_req_friendly_name': 'pwdKeyFetch',
                'fb_api_caller_class': 'com.facebook.auth.login.AuthOperations',
                'access_token': '438142079694454|fc0a7caa49b192f64f6f5a6d9643bb28'
            }
            response = requests.post(url, params=params).json()
            return response.get('public_key'), str(response.get('key_id', '25'))
        except Exception as e:
            raise Exception(f"Public key fetch error: {e}")

    @staticmethod
    def encrypt(password, public_key=None, key_id="25"):
        if public_key is None:
            public_key, key_id = FacebookPasswordEncryptor.get_public_key()
        try:
            rand_key = get_random_bytes(32)
            iv = get_random_bytes(12)
            pubkey = RSA.import_key(public_key)
            cipher_rsa = PKCS1_v1_5.new(pubkey)
            encrypted_rand_key = cipher_rsa.encrypt(rand_key)
            cipher_aes = AES.new(rand_key, AES.MODE_GCM, nonce=iv)
            current_time = int(time.time())
            cipher_aes.update(str(current_time).encode("utf-8"))
            encrypted_passwd, auth_tag = cipher_aes.encrypt_and_digest(password.encode("utf-8"))
            buf = io.BytesIO()
            buf.write(bytes([1, int(key_id)]))
            buf.write(iv)
            buf.write(struct.pack("<h", len(encrypted_rand_key)))
            buf.write(encrypted_rand_key)
            buf.write(auth_tag)
            buf.write(encrypted_passwd)
            encoded = base64.b64encode(buf.getvalue()).decode("utf-8")
            return f"#PWD_FB4A:2:{current_time}:{encoded}"
        except Exception as e:
            raise Exception(f"Encryption error: {e}")


class FacebookAppTokens:
    APPS = {
        'FB_ANDROID': {'name': 'Facebook For Android', 'app_id': '350685531728'},
        'MESSENGER_ANDROID': {'name': 'Facebook Messenger For Android', 'app_id': '256002347743983'},
        'FB_LITE': {'name': 'Facebook For Lite', 'app_id': '275254692598279'},
        'MESSENGER_LITE': {'name': 'Facebook Messenger For Lite', 'app_id': '200424423651082'},
        'ADS_MANAGER_ANDROID': {'name': 'Ads Manager App For Android', 'app_id': '438142079694454'},
        'PAGES_MANAGER_ANDROID': {'name': 'Pages Manager For Android', 'app_id': '121876164619130'}
    }

    @staticmethod
    def get_app_id(app_key):
        app = FacebookAppTokens.APPS.get(app_key)
        return app['app_id'] if app else None

    @staticmethod
    def get_all_app_keys():
        return list(FacebookAppTokens.APPS.keys())

    @staticmethod
    def extract_token_prefix(token):
        for i, char in enumerate(token):
            if char.islower():
                return token[:i]
        return token


class FacebookLogin:
    API_URL = "https://b-graph.facebook.com/auth/login"
    ACCESS_TOKEN = "350685531728|62f8ce9f74b12f84c123cc23437a4a32"
    API_KEY = "882a8490361da98702bf97a021ddc14d"
    SIG = "214049b9f17c38bd767de53752b53946"

    BASE_HEADERS = {
        "content-type": "application/x-www-form-urlencoded",
        "x-fb-net-hni": "45201",
        "zero-rated": "0",
        "x-fb-sim-hni": "45201",
        "x-fb-connection-quality": "EXCELLENT",
        "x-fb-friendly-name": "authenticate",
        "x-fb-connection-bandwidth": "78032897",
        "x-tigon-is-retry": "False",
        "authorization": "OAuth null",
        "x-fb-connection-type": "WIFI",
        "x-fb-device-group": "3342",
        "priority": "u=3,i",
        "x-fb-http-engine": "Liger",
        "x-fb-client-ip": "True",
        "x-fb-server-cluster": "True"
    }

    def __init__(self, uid_phone_mail, password, machine_id=None, convert_token_to=None, convert_all_tokens=False):
        self.uid_phone_mail = uid_phone_mail
        if password.startswith("#PWD_FB4A"):
            self.password = password
        else:
            self.password = FacebookPasswordEncryptor.encrypt(password)

        if convert_all_tokens:
            self.convert_token_to = FacebookAppTokens.get_all_app_keys()
        elif convert_token_to:
            self.convert_token_to = convert_token_to if isinstance(convert_token_to, list) else [convert_token_to]
        else:
            self.convert_token_to = []

        self.session = requests.Session()
        self.device_id = str(uuid.uuid4())
        self.adid = str(uuid.uuid4())
        self.secure_family_device_id = str(uuid.uuid4())
        self.machine_id = machine_id if machine_id else self._generate_machine_id()
        self.jazoest = ''.join(random.choices(string.digits, k=5))
        self.sim_serial = ''.join(random.choices(string.digits, k=20))
        self.headers = self._build_headers()
        self.data = self._build_data()

    @staticmethod
    def _generate_machine_id():
        return ''.join(random.choices(string.ascii_letters + string.digits, k=24))

    def _build_headers(self):
        headers = self.BASE_HEADERS.copy()
        headers.update({
            "x-fb-request-analytics-tags": '{"network_tags":{"product":"350685531728","retry_attempt":"0"},"application_tags":"unknown"}',
            "user-agent": "Dalvik/2.1.0 (Linux; U; Android 9; 23113RKC6C Build/PQ3A.190705.08211809) [FBAN/FB4A;FBAV/417.0.0.33.65;FBPN/com.facebook.katana;FBLC/vi_VN;FBBV/480086274;FBCR/MobiFone;FBMF/Redmi;FBBD/Redmi;FBDV/23113RKC6C;FBSV/9;FBCA/x86:armeabi-v7a;FBDM/{density=1.5,width=1280,height=720};FB_FW/1;FBRV/0;]"
        })
        return headers

    def _build_data(self):
        base_data = {
            "format": "json",
            "email": self.uid_phone_mail,
            "password": self.password,
            "credentials_type": "password",
            "generate_session_cookies": "1",
            "locale": "vi_VN",
            "client_country_code": "VN",
            "api_key": self.API_KEY,
            "access_token": self.ACCESS_TOKEN
        }
        base_data.update({
            "adid": self.adid,
            "device_id": self.device_id,
            "generate_analytics_claim": "1",
            "community_id": "",
            "linked_guest_account_userid": "",
            "cpl": "true",
            "try_num": "1",
            "family_device_id": self.device_id,
            "secure_family_device_id": self.secure_family_device_id,
            "sim_serials": f'["{self.sim_serial}"]',
            "openid_flow": "android_login",
            "openid_provider": "google",
            "openid_tokens": "[]",
            "account_switcher_uids": f'["{self.uid_phone_mail}"]',
            "fb4a_shared_phone_cpl_experiment": "fb4a_shared_phone_nonce_cpl_at_risk_v3",
            "fb4a_shared_phone_cpl_group": "enable_v3_at_risk",
            "enroll_misauth": "false",
            "error_detail_type": "button_with_disabled",
            "source": "login",
            "machine_id": self.machine_id,
            "jazoest": self.jazoest,
            "meta_inf_fbmeta": "V2_UNTAGGED",
            "advertiser_id": self.adid,
            "encrypted_msisdn": "",
            "currently_logged_in_userid": "0",
            "fb_api_req_friendly_name": "authenticate",
            "fb_api_caller_class": "Fb4aAuthHandler",
            "sig": self.SIG
        })
        return base_data

    def _convert_token(self, access_token, target_app):
        try:
            app_id = FacebookAppTokens.get_app_id(target_app)
            if not app_id:
                return None
            response = requests.post(
                'https://api.facebook.com/method/auth.getSessionforApp',
                data={
                    'access_token': access_token,
                    'format': 'json',
                    'new_app_id': app_id,
                    'generate_session_cookies': '1'
                }, timeout=15
            )
            result = response.json()
            if 'access_token' in result:
                token = result['access_token']
                prefix = FacebookAppTokens.extract_token_prefix(token)
                cookies_dict = {}
                cookies_string = ""
                if 'session_cookies' in result:
                    for cookie in result['session_cookies']:
                        cookies_dict[cookie['name']] = cookie['value']
                        cookies_string += f"{cookie['name']}={cookie['value']}; "
                return {
                    'token_prefix': prefix,
                    'access_token': token,
                    'cookies': {
                        'dict': cookies_dict,
                        'string': cookies_string.rstrip('; ')
                    }
                }
            return None
        except Exception:
            return None

    def _parse_success_response(self, response_json):
        original_token = response_json.get('access_token')
        original_prefix = FacebookAppTokens.extract_token_prefix(original_token)
        result = {
            'success': True,
            'original_token': {
                'token_prefix': original_prefix,
                'access_token': original_token
            },
            'cookies': {}
        }
        if 'session_cookies' in response_json:
            cookies_dict = {}
            cookies_string = ""
            for cookie in response_json['session_cookies']:
                cookies_dict[cookie['name']] = cookie['value']
                cookies_string += f"{cookie['name']}={cookie['value']}; "
            result['cookies'] = {
                'dict': cookies_dict,
                'string': cookies_string.rstrip('; ')
            }
        if self.convert_token_to:
            result['converted_tokens'] = {}
            for target_app in self.convert_token_to:
                converted = self._convert_token(original_token, target_app)
                if converted:
                    result['converted_tokens'][target_app] = converted
        return result

    def _handle_2fa_manual(self, error_data):
        return {
            'requires_2fa': True,
            'login_first_factor': error_data['login_first_factor'],
            'uid': error_data['uid']
        }

    def login(self):
        try:
            response = self.session.post(self.API_URL, headers=self.headers, data=self.data, timeout=30)
            response_json = response.json()
            if 'access_token' in response_json:
                return self._parse_success_response(response_json)
            if 'error' in response_json:
                error_data = response_json.get('error', {}).get('error_data', {})
                if 'login_first_factor' in error_data and 'uid' in error_data:
                    return self._handle_2fa_manual(error_data)
                return {
                    'success': False,
                    'error': response_json['error'].get('message', 'Unknown error'),
                    'error_user_msg': response_json['error'].get('error_user_msg')
                }
            return {'success': False, 'error': 'Unknown response format'}
        except json.JSONDecodeError:
            return {'success': False, 'error': 'Invalid JSON response'}
        except Exception as e:
            return {'success': False, 'error': str(e)}


# ===========================================
# SMART TOKEN EXTRACTOR (NEW)
# ===========================================

class SmartTokenExtractor:
    """Multiple strategies + auto long-lived conversion."""

    CLIENT_PROFILES = [
        {"name": "FB4A", "ua": "Dalvik/2.1.0 (Linux; U; Android 9; 23113RKC6C Build/PQ3A.190705.08211809) [FBAN/FB4A;FBAV/417.0.0.33.65;FBPN/com.facebook.katana;FBLC/vi_VN;FBBV/480086274;FBCR/MobiFone;FBMF/Redmi;FBBD/Redmi;FBDV/23113RKC6C;FBSV/9;FBCA/x86:armeabi-v7a;FBDM/{density=1.5,width=1280,height=720};FB_FW/1;FBRV/0;]"},
        {"name": "MESSENGER", "ua": "Dalvik/2.1.0 (Linux; U; Android 9; SM-G960F) [FBAN/Orca-Android;FBAV/430.0.0.14.109;FBPN/com.facebook.orca;FBLC/vi_VN;FBBV/520460044;FBCR/MobiFone;FBMF/samsung;FBBD/samsung;FBDV/SM-G960F;FBSV/9;FBCA/armeabi-v7a:armeabi;FBDM/{density=2.0,width=720,height=1280};FB_FW/1;FBRV/0;]"},
        {"name": "FB_LITE", "ua": "Dalvik/2.1.0 (Linux; U; Android 9; Redmi 7A) [FBAN/Lite;FBAV/300.0.0.10.100;FBPN/com.facebook.lite;FBLC/vi_VN;FBBV/310320978;FBCR/MobiFone;FBMF/Xiaomi;FBBD/Xiaomi;FBDV/Redmi 7A;FBSV/9;FBCA/armeabi-v7a;FB_FW/1;FBRV/0;]"},
    ]

    def __init__(self, email, password):
        self.email = email
        self.password = password
        self.attempts = []
        self.fb_login = None

    def extract(self):
        # Method 1: Standard
        result = self._try_method("standard", None)
        if result.get("success"):
            return self._finalize(result, "standard")
        if result.get("requires_2fa"):
            result["smart_mode"] = True
            result["method_used"] = "standard"
            result["attempts"] = self.attempts
            return result

        # Method 2: Messenger
        result = self._try_method("alt", "MESSENGER")
        if result.get("success"):
            return self._finalize(result, "messenger")
        if result.get("requires_2fa"):
            result["smart_mode"] = True
            result["method_used"] = "messenger"
            result["attempts"] = self.attempts
            return result

        # Method 3: FB Lite
        result = self._try_method("alt", "FB_LITE")
        if result.get("success"):
            return self._finalize(result, "fb_lite")
        if result.get("requires_2fa"):
            result["smart_mode"] = True
            result["method_used"] = "fb_lite"
            result["attempts"] = self.attempts
            return result

        # Method 4: Retry
        time.sleep(1.5)
        result = self._try_method("retry", None)
        if result.get("success"):
            return self._finalize(result, "retry")
        if result.get("requires_2fa"):
            result["smart_mode"] = True
            result["method_used"] = "retry"
            result["attempts"] = self.attempts
            return result

        return {
            "success": False,
            "error": "All methods failed — check credentials or 2FA",
            "attempts": self.attempts,
        }

    def _try_method(self, label, client_name):
        try:
            fb = FacebookLogin(
                uid_phone_mail=self.email,
                password=self.password,
                convert_all_tokens=True,
            )
            if client_name:
                for prof in self.CLIENT_PROFILES:
                    if prof["name"] == client_name:
                        fb.headers["user-agent"] = prof["ua"]
                        break
            result = fb.login()
            self.attempts.append({
                "method": label,
                "client": client_name or "default",
                "status": "success" if result.get("success") else ("2fa" if result.get("requires_2fa") else "failed"),
            })
            if result.get("success") or result.get("requires_2fa"):
                self.fb_login = fb
            return result
        except Exception as e:
            self.attempts.append({"method": label, "client": client_name, "status": f"error: {e}"})
            return {"success": False, "error": str(e)}

    def _finalize(self, result, method_used):
        result["smart_mode"] = True
        result["method_used"] = method_used
        result["attempts"] = self.attempts
        original = result.get("original_token", {}).get("access_token")
        if not original:
            return result
        long_lived = self._get_long_lived_token(original)
        if long_lived:
            result["long_lived_token"] = {
                "access_token": long_lived,
                "note": "60 दिन वैध — expiry का झंझट खत्म",
            }
        info = self._get_token_info(long_lived or original)
        if info:
            result["token_info"] = info
        return result

    def _get_long_lived_token(self, short_token):
        try:
            r = requests.get(
                "https://graph.facebook.com/oauth/access_token",
                params={
                    "grant_type": "fb_exchange_token",
                    "client_id": "350685531728",
                    "client_secret": "62f8ce9f74b12f84c123cc23437a4a32",
                    "fb_exchange_token": short_token,
                }, timeout=15,
            )
            return r.json().get("access_token")
        except Exception:
            return None

    def _get_token_info(self, token):
        try:
            r = requests.get(
                "https://graph.facebook.com/debug_token",
                params={
                    "input_token": token,
                    "access_token": "350685531728|62f8ce9f74b12f84c123cc23437a4a32",
                }, timeout=10,
            )
            return r.json().get("data", {})
        except Exception:
            return {}


# ===========================================
# FLASK APP
# ===========================================

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'smart_token_extractor_2024')
login_sessions = {}

HTML_TEMPLATE = '''
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>PRINCE — Smart Token Studio</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Outfit:wght@400;600;700;800;900&family=JetBrains+Mono:wght@400;500;600&display=swap" rel="stylesheet">
<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css">
<style>
* { margin:0; padding:0; box-sizing:border-box; font-family:'Outfit', system-ui, sans-serif; }

:root {
    --gold: #f5c84c;
    --gold-soft: rgba(245, 200, 76, 0.22);
    --pink: #ff5ca8;
    --accent: #38e8ff;
    --success: #00d68f;
    --danger: #ff4d67;
    --warning: #ffb020;
    --bg-card: rgba(14, 18, 34, 0.72);
    --border-card: rgba(245, 200, 76, 0.24);
    --text-primary: #f6f7fb;
    --text-secondary: #a8b0c8;
}

html, body { min-height:100vh; overflow-x:hidden; color:var(--text-primary); }

/* PREMIUM STUDIO BACKGROUND */
body {
    background:
        radial-gradient(circle at 12% 18%, rgba(245, 200, 76, 0.14), transparent 36%),
        radial-gradient(circle at 88% 82%, rgba(56, 232, 255, 0.13), transparent 40%),
        linear-gradient(135deg, #070913 0%, #0e1326 48%, #161029 100%);
    position: relative;
}

body::before, body::after {
    content:''; position:fixed; border-radius:50%; filter:blur(100px);
    z-index:-1; pointer-events:none;
}
body::before {
    width:420px; height:420px; background:rgba(245,200,76,0.14);
    top:-120px; left:-120px; animation: floatOrb 14s ease-in-out infinite;
}
body::after {
    width:480px; height:480px; background:rgba(255,92,168,0.12);
    bottom:-150px; right:-140px; animation: floatOrb 18s ease-in-out infinite reverse;
}
@keyframes floatOrb {
    0%,100% { transform: translate(0,0) scale(1); }
    50%     { transform: translate(45px,-40px) scale(1.1); }
}

.grid-overlay {
    position:fixed; inset:0; z-index:-1; pointer-events:none; opacity:0.09;
    background-image:
        linear-gradient(rgba(245,200,76,0.22) 1px, transparent 1px),
        linear-gradient(90deg, rgba(245,200,76,0.22) 1px, transparent 1px);
    background-size: 64px 64px;
}

.particles { position:fixed; inset:0; z-index:-1; pointer-events:none; }
.particle {
    position:absolute; background: var(--gold); border-radius:50%;
    box-shadow: 0 0 10px rgba(245,200,76,0.65);
    animation: floatParticle 25s infinite linear;
}
@keyframes floatParticle {
    0%   { transform: translateY(0) translateX(0); opacity:0; }
    15%  { opacity:0.55; }
    85%  { opacity:0.55; }
    100% { transform: translateY(-120vh) translateX(35px); opacity:0; }
}

.container {
    max-width:1220px; margin:0 auto; padding:32px 22px;
    display:grid; grid-template-columns:1.05fr 0.95fr; gap:28px;
    min-height:100vh; align-items:center;
}
@media (max-width: 900px) { .container { grid-template-columns:1fr; } }

/* HERO */
.hero-section {
    text-align:left; padding:38px 34px;
    background: var(--bg-card);
    backdrop-filter: blur(22px);
    -webkit-backdrop-filter: blur(22px);
    border-radius:26px;
    border: 1px solid var(--border-card);
    box-shadow: 0 24px 70px rgba(0,0,0,0.55), inset 0 1px 0 rgba(255,255,255,0.06);
    position:relative; overflow:hidden;
    animation: fadeUp 0.75s ease;
}
.hero-section::before {
    content:''; position:absolute; top:0; left:0; right:0; height:3px;
    background: linear-gradient(90deg, var(--gold), var(--pink), var(--accent));
}
@keyframes fadeUp { from { opacity:0; transform: translateY(18px); } to { opacity:1; transform: translateY(0); } }

.brand-top {
    display:flex; align-items:center; gap:18px; margin-bottom:20px;
}
.brand-emblem {
    width:72px; height:72px; border-radius:20px; flex-shrink:0;
    display:flex; align-items:center; justify-content:center;
    background: linear-gradient(135deg, rgba(245,200,76,0.2), rgba(255,92,168,0.16));
    border: 1.5px solid rgba(245,200,76,0.55);
    box-shadow: 0 0 28px rgba(245,200,76,0.22);
    color: var(--gold); font-size:1.9rem;
}
.brand-pill {
    display:inline-flex; align-items:center; gap:7px;
    padding:5px 12px; border-radius:999px;
    font-size:0.74rem; font-weight:700; letter-spacing:0.8px; text-transform:uppercase;
    color: var(--gold); background: rgba(245,200,76,0.12);
    border: 1px solid rgba(245,200,76,0.3); margin-bottom:8px;
}

.title {
    font-size:2.75rem; font-weight:900; letter-spacing:3px; line-height:1.05;
    background: linear-gradient(135deg, #fff3c4 0%, var(--gold) 45%, var(--pink) 100%);
    -webkit-background-clip:text; -webkit-text-fill-color:transparent; background-clip:text;
}
.subtitle {
    font-size:0.98rem; color:var(--text-secondary);
    margin-bottom:20px; line-height:1.6;
}

/* NEW ID NOTICE */
.new-id-notice {
    display:flex; align-items:flex-start; gap:14px;
    padding:16px 18px; border-radius:16px; margin-bottom:22px;
    background: linear-gradient(135deg, rgba(245,200,76,0.14), rgba(255,176,32,0.07));
    border: 1px solid rgba(245,200,76,0.45);
    box-shadow: inset 0 1px 0 rgba(255,255,255,0.05);
}
.new-id-notice i {
    color: var(--gold); font-size:1.25rem; margin-top:2px; flex-shrink:0;
}
.new-id-notice strong {
    display:block; color: #ffe79a; font-size:0.96rem; margin-bottom:4px; letter-spacing:0.3px;
}
.new-id-notice p {
    color: #d8dceb; font-size:0.86rem; line-height:1.5;
}

.features {
    display:grid; grid-template-columns:repeat(2,1fr); gap:14px;
}
.feature {
    background: rgba(255,255,255,0.03);
    padding:16px; border-radius:16px;
    border:1px solid rgba(255,255,255,0.08);
    transition: all 0.28s ease;
}
.feature:hover {
    transform: translateY(-3px);
    border-color: rgba(245,200,76,0.5);
    background: rgba(245,200,76,0.06);
}
.feature i { font-size:1.35rem; color: var(--gold); margin-bottom:8px; }
.feature h3 { font-size:0.95rem; color:#fff; margin-bottom:4px; }
.feature p { font-size:0.78rem; color: var(--text-secondary); line-height:1.4; }

/* LOGIN FORM */
.login-form {
    background: var(--bg-card);
    backdrop-filter: blur(22px);
    -webkit-backdrop-filter: blur(22px);
    padding:36px 32px; border-radius:26px;
    border:1px solid var(--border-card);
    box-shadow: 0 24px 70px rgba(0,0,0,0.55), inset 0 1px 0 rgba(255,255,255,0.06);
    animation: fadeUp 0.95s ease;
}
.form-title {
    font-size:1.55rem; margin-bottom:10px; font-weight:800;
    text-align:center;
    background: linear-gradient(135deg, #fff3c4, var(--gold), var(--pink));
    -webkit-background-clip:text; -webkit-text-fill-color:transparent; background-clip:text;
}
.form-caption {
    text-align:center; font-size:0.84rem; color:var(--text-secondary);
    margin-bottom:22px; padding-bottom:14px;
    border-bottom:1px solid rgba(255,255,255,0.08);
}
.form-caption span { color:#ffe79a; font-weight:600; }

.form-group { position:relative; margin-bottom:20px; }
.form-group input {
    width:100%; padding:14px 48px 14px 18px;
    background: rgba(255,255,255,0.04);
    border:1.5px solid rgba(255,255,255,0.14);
    border-radius:14px;
    color:#fff; font-size:0.98rem;
    transition: all 0.25s ease;
}
.form-group input:focus {
    outline:none; border-color: var(--gold);
    background: rgba(255,255,255,0.07);
    box-shadow: 0 0 0 4px rgba(245,200,76,0.14);
}
.form-group label {
    position:absolute; left:18px; top:50%;
    transform: translateY(-50%);
    color: var(--text-secondary);
    transition: all 0.25s ease; pointer-events:none;
    font-size:0.94rem;
}
.form-group input:focus + label,
.form-group input:not(:placeholder-shown) + label {
    top:-9px; left:14px; font-size:0.75rem;
    color: var(--gold);
    background: #0d1224;
    padding: 0 8px; border-radius:5px;
}
.form-group i.field-icon {
    position:absolute; right:18px; top:50%;
    transform: translateY(-50%); color: var(--text-secondary);
}
.toggle-password {
    position:absolute; right:44px; top:50%;
    transform: translateY(-50%); cursor:pointer;
    color: var(--text-secondary); transition: color 0.25s;
}
.toggle-password:hover { color: var(--gold); }

.btn {
    width:100%; padding:15px;
    background: linear-gradient(135deg, #ffe07d, var(--gold) 55%, var(--pink));
    color:#0a0d1a;
    border:none; border-radius:14px;
    font-size:1rem; font-weight:800;
    cursor:pointer; transition: all 0.28s ease;
    text-transform:uppercase; letter-spacing:1.1px;
    box-shadow: 0 10px 28px rgba(245,200,76,0.28);
}
.btn:hover { transform: translateY(-2px); box-shadow: 0 14px 36px rgba(245,200,76,0.42); }
.btn:disabled { opacity:0.6; cursor:not-allowed; transform:none; }

.loading {
    display:inline-block; width:18px; height:18px;
    border:3px solid rgba(10,13,26,0.25);
    border-radius:50%; border-top-color:#0a0d1a;
    animation: spin 0.9s linear infinite;
}
@keyframes spin { to { transform: rotate(360deg); } }

/* ALERTS */
.alert {
    padding:13px 16px; border-radius:12px;
    margin:14px 0; display:none; font-size:0.9rem;
    animation: slideIn 0.28s ease;
}
@keyframes slideIn { from { transform: translateX(-14px); opacity:0; } to { transform:translateX(0); opacity:1; } }
.alert-success { background: rgba(0,214,143,0.14); border:1px solid rgba(0,214,143,0.4); color:#00e59b; }
.alert-error   { background: rgba(255,77,103,0.14); border:1px solid rgba(255,77,103,0.4); color:#ff6b81; }
.alert-warning { background: rgba(255,176,32,0.14); border:1px solid rgba(255,176,32,0.45); color:#ffc658; }

/* RESULTS */
.results-section {
    display:none; margin-top:24px;
    padding:20px;
    background: rgba(255,255,255,0.03);
    border-radius:18px;
    border:1px solid rgba(245,200,76,0.32);
    animation: fadeIn 0.4s ease;
    max-height: 600px; overflow-y:auto;
}
@keyframes fadeIn { from { opacity:0; transform: translateY(12px); } to { opacity:1; transform:translateY(0); } }

.token-box {
    background: rgba(5,8,18,0.65);
    padding:14px; border-radius:12px; margin:10px 0;
    word-break: break-all; font-family: 'JetBrains Mono', 'Consolas', monospace;
    font-size:0.81rem; border:1px solid rgba(245,200,76,0.16);
    transition: all 0.25s ease; color:#e6eaf5;
}
.token-box:hover { border-color: var(--gold); }

.token-title {
    color: var(--gold); font-weight:700; margin-bottom:8px;
    display:flex; align-items:center; justify-content:space-between; gap:10px;
    font-family: 'Outfit', sans-serif; font-size:0.88rem;
}
.copy-btn {
    background: linear-gradient(135deg, var(--gold), var(--pink));
    color:#0a0d1a; border:none;
    padding:5px 12px; border-radius:7px;
    cursor:pointer; font-size:0.72rem; font-weight:800;
    transition: all 0.2s ease;
}
.copy-btn:hover { transform: scale(1.04); }

/* SMART MODE TOGGLE */
.smart-toggle {
    display:flex; align-items:center; gap:12px;
    padding:14px 16px; margin-bottom:20px;
    background: rgba(245,200,76,0.08);
    border-radius:14px;
    border:1px solid rgba(245,200,76,0.25);
}
.smart-toggle label { font-size:0.9rem; color:#fff; font-weight:600; cursor:pointer; }
.switch { position:relative; display:inline-block; width:50px; height:26px; flex-shrink:0; }
.switch input { opacity:0; width:0; height:0; }
.slider {
    position:absolute; cursor:pointer; inset:0;
    background: rgba(255,255,255,0.16);
    border-radius:26px; transition:.35s;
    border:1px solid rgba(245,200,76,0.3);
}
.slider:before {
    position:absolute; content:"";
    height:18px; width:18px; left:4px; bottom:3px;
    background:#fff; border-radius:50%; transition:.35s;
}
input:checked + .slider {
    background: linear-gradient(135deg, var(--gold), var(--pink));
    box-shadow: 0 0 16px rgba(245,200,76,0.45);
}
input:checked + .slider:before { transform: translateX(24px); }

/* 2FA Modal */
.twofa-modal {
    display:none; position:fixed; inset:0;
    background: rgba(6,8,16,0.92);
    z-index:1000; align-items:center; justify-content:center;
    padding:20px;
}
.twofa-content {
    background: rgba(14,18,34,0.96);
    backdrop-filter: blur(22px);
    padding:34px; border-radius:24px;
    border:1px solid rgba(255,176,32,0.45);
    box-shadow: 0 30px 80px rgba(0,0,0,0.65);
    max-width:480px; width:100%;
    animation: modalIn 0.35s ease;
}
@keyframes modalIn { from { opacity:0; transform: scale(0.9); } to { opacity:1; transform: scale(1); } }

.results-section::-webkit-scrollbar { width:6px; }
.results-section::-webkit-scrollbar-track { background: transparent; }
.results-section::-webkit-scrollbar-thumb { background: rgba(245,200,76,0.35); border-radius:3px; }
</style>
</head>
<body>

<div class="grid-overlay"></div>
<div class="particles" id="particles"></div>

<div class="container">
    <div class="hero-section">
        <div class="brand-top">
            <div class="brand-emblem">
                <i class="fas fa-crown"></i>
            </div>
            <div>
                <div class="brand-pill"><i class="fas fa-sparkles"></i> PRINCE EDITION</div>
                <h1 class="title">PRINCE</h1>
            </div>
        </div>

        <p class="subtitle">Smart Token Studio — Multiple strategies + Auto 60-day long-lived token conversion &amp; multi-app session export.</p>

        <div class="new-id-notice">
            <i class="fas fa-circle-info"></i>
            <div>
                <strong>Important Notice: Only New ID Tokens Supported</strong>
                <p>Is tool se <strong>sirf new ID ka hi token niklega</strong>. Purani ya older accounts par login/checkpoint/block aane ke chances zyada rehte hain, isliye fresh ID use karein.</p>
            </div>
        </div>

        <div class="features">
            <div class="feature">
                <i class="fas fa-shield-alt"></i>
                <h3>Secure Login</h3>
                <p>AES-GCM encrypted password</p>
            </div>
            <div class="feature">
                <i class="fas fa-infinity"></i>
                <h3>Long-Lived</h3>
                <p>Auto 60-day token</p>
            </div>
            <div class="feature">
                <i class="fas fa-bolt"></i>
                <h3>Smart Retry</h3>
                <p>4 methods try kare</p>
            </div>
            <div class="feature">
                <i class="fas fa-sync-alt"></i>
                <h3>All Apps</h3>
                <p>Convert to all FB apps</p>
            </div>
        </div>
    </div>

    <div class="login-form">
        <h2 class="form-title">PRINCE Token Extractor</h2>
        <div class="form-caption">Note: <span>Only new ID</span> se best token output milega.</div>

        <div class="alert" id="alert"></div>

        <form id="loginForm">
            <div class="smart-toggle">
                <label class="switch">
                    <input type="checkbox" id="smartMode" checked>
                    <span class="slider"></span>
                </label>
                <label for="smartMode">Smart Mode (auto long-lived token)</label>
            </div>

            <div class="form-group">
                <input type="text" id="email" placeholder=" " required>
                <label>Email / Phone</label>
                <i class="fas fa-user-circle field-icon"></i>
            </div>

            <div class="form-group">
                <input type="password" id="password" placeholder=" " required>
                <label>Password</label>
                <i class="fas fa-lock field-icon"></i>
                <span class="toggle-password" onclick="togglePassword()">
                    <i class="fas fa-eye"></i>
                </span>
            </div>

            <button type="submit" class="btn" id="loginBtn">
                <span id="btnText">Extract Token</span>
                <span id="btnLoading" class="loading" style="display:none;"></span>
            </button>
        </form>

        <div class="results-section" id="results">
            <h3 style="color: var(--gold); margin-bottom:15px; text-align:center;">
                <i class="fas fa-check-circle"></i> Login Successful
            </h3>
            <div id="tokenInfoBadge"></div>
            <div id="longLivedBox"></div>
            <div class="token-box">
                <div class="token-title">
                    <span><i class="fas fa-key"></i> Original Token</span>
                    <button class="copy-btn" onclick="copyToken('originalTokenText')">Copy</button>
                </div>
                <div id="originalTokenText"></div>
            </div>
            <div class="token-box">
                <div class="token-title">
                    <span><i class="fas fa-cookie"></i> Cookies</span>
                    <button class="copy-btn" onclick="copyToken('cookiesText')">Copy</button>
                </div>
                <div id="cookiesText"></div>
            </div>
            <div id="convertedTokens"></div>
            <div id="attemptsLog"></div>
        </div>
    </div>
</div>

<!-- 2FA Modal -->
<div class="twofa-modal" id="twofaModal">
    <div class="twofa-content">
        <h2 style="color: var(--warning); margin-bottom:15px; text-align:center;">
            <i class="fas fa-shield-alt"></i> 2FA Required
        </h2>
        <p style="margin-bottom:25px; color: var(--text-secondary); text-align:center; font-size:0.9rem;">
            Facebook ने OTP भेजा है। WhatsApp/Mobile check करें और code डालें।
        </p>
        <div class="form-group">
            <input type="text" id="otpCode" placeholder=" " maxlength="8">
            <label>Enter OTP Code</label>
            <i class="fas fa-sms field-icon"></i>
        </div>
        <div style="display:flex; gap:12px; margin-top:20px;">
            <button class="btn" onclick="submitOTP()" style="flex:1;">Verify</button>
            <button class="btn" onclick="close2FAModal()"
                    style="flex:1; background: rgba(255,77,103,0.22); color:#ff6b81;
                    box-shadow: 0 8px 25px rgba(255,77,103,0.2);">Cancel</button>
        </div>
    </div>
</div>

<script>
// Particles
(function initParticles() {
    const wrap = document.getElementById('particles');
    for (let i = 0; i < 36; i++) {
        const p = document.createElement('div');
        p.className = 'particle';
        const s = Math.random() * 3.5 + 1;
        p.style.width = s + 'px';
        p.style.height = s + 'px';
        p.style.left = Math.random() * 100 + '%';
        p.style.top = (Math.random() * 100 + 100) + '%';
        p.style.animationDelay = (Math.random() * 20) + 's';
        p.style.animationDuration = (16 + Math.random() * 14) + 's';
        wrap.appendChild(p);
    }
})();

function showAlert(msg, type) {
    const a = document.getElementById('alert');
    a.textContent = msg;
    a.className = 'alert alert-' + (type || 'error');
    a.style.display = 'block';
    setTimeout(() => a.style.display = 'none', 6000);
}

function togglePassword() {
    const inp = document.getElementById('password');
    const ic = document.querySelector('.toggle-password i');
    if (inp.type === 'password') { inp.type = 'text'; ic.className = 'fas fa-eye-slash'; }
    else { inp.type = 'password'; ic.className = 'fas fa-eye'; }
}

function copyToken(id) {
    const t = document.getElementById(id).textContent;
    navigator.clipboard.writeText(t).then(() => showAlert('Copied!', 'success'));
}

let twofaData = null;
function show2FAModal(data) {
    twofaData = data;
    document.getElementById('twofaModal').style.display = 'flex';
    document.getElementById('otpCode').focus();
}
function close2FAModal() {
    document.getElementById('twofaModal').style.display = 'none';
    twofaData = null;
}

function setLoading(on) {
    const btn = document.getElementById('loginBtn');
    btn.disabled = on;
    document.getElementById('btnText').style.display = on ? 'none' : 'block';
    document.getElementById('btnLoading').style.display = on ? 'inline-block' : 'none';
}

function submitOTP() {
    const otp = document.getElementById('otpCode').value.trim();
    if (!otp) return showAlert('OTP डालें', 'error');
    setLoading(true);
    fetch('/verify_2fa', {
        method: 'POST',
        headers: {'Content-Type':'application/json'},
        body: JSON.stringify({session_id: twofaData.session_id, otp_code: otp})
    })
    .then(r => r.json())
    .then(d => {
        if (d.success) { showResults(d); close2FAModal(); }
        else showAlert(d.error || 'OTP failed', 'error');
    })
    .catch(e => showAlert('Network: ' + e, 'error'))
    .finally(() => setLoading(false));
}

function showResults(data) {
    const infoWrap = document.getElementById('tokenInfoBadge');
    if (data.token_info && Object.keys(data.token_info).length) {
        const i = data.token_info;
        const exp = i.expires_at ? new Date(i.expires_at * 1000).toLocaleString() : 'Never';
        infoWrap.innerHTML = `
            <div style="background: rgba(56,232,255,0.09); padding:12px 16px; border-radius:12px;
                        margin-bottom:12px; font-size:0.82rem; color:#c8d0e5;
                        border:1px solid rgba(56,232,255,0.28);">
                <b style="color:#38e8ff;">Token Info</b><br>
                App: <b>${i.app_id || '-'}</b> &nbsp;|&nbsp;
                Valid: <b>${i.is_valid ? 'Yes' : 'No'}</b> &nbsp;|&nbsp;
                Expires: <b>${exp}</b>
            </div>`;
    } else { infoWrap.innerHTML = ''; }

    const llWrap = document.getElementById('longLivedBox');
    if (data.long_lived_token) {
        llWrap.innerHTML = `
            <div class="token-box" style="border-color:var(--gold); background: rgba(245,200,76,0.08);">
                <div class="token-title">
                    <span><i class="fas fa-infinity"></i> Long-Lived Token (60 days)</span>
                    <button class="copy-btn" onclick="copyToken('llText')">Copy</button>
                </div>
                <div id="llText">${data.long_lived_token.access_token}</div>
                <div style="font-size:0.74rem; color:var(--gold); margin-top:8px;">
                    ${data.long_lived_token.note || ''}
                </div>
            </div>`;
    } else { llWrap.innerHTML = ''; }

    document.getElementById('originalTokenText').textContent =
        (data.original_token && data.original_token.access_token) || '-';
    document.getElementById('cookiesText').textContent =
        (data.cookies && data.cookies.string) || 'No cookies';

    const conv = document.getElementById('convertedTokens');
    if (data.converted_tokens && Object.keys(data.converted_tokens).length) {
        const names = {
            FB_ANDROID:'Facebook Android', MESSENGER_ANDROID:'Messenger',
            FB_LITE:'FB Lite', MESSENGER_LITE:'Messenger Lite',
            ADS_MANAGER_ANDROID:'Ads Manager', PAGES_MANAGER_ANDROID:'Pages Manager'
        };
        let html = '<h4 style="color:var(--gold); margin:15px 0 8px; font-size:0.9rem;">' +
                   '<i class="fas fa-exchange-alt"></i> Converted Tokens</h4>';
        for (const [k, v] of Object.entries(data.converted_tokens)) {
            html += `<div class="token-box">
                <div class="token-title">
                    <span><i class="fas fa-mobile-alt"></i> ${names[k] || k}</span>
                    <button class="copy-btn" onclick="copyToken('tk_${k}')">Copy</button>
                </div>
                <div id="tk_${k}">${v.access_token}</div>
            </div>`;
        }
        conv.innerHTML = html;
    } else { conv.innerHTML = ''; }

    const log = document.getElementById('attemptsLog');
    if (data.attempts && data.attempts.length) {
        let html = '<div style="margin-top:15px; font-size:0.76rem; color:var(--text-secondary);">' +
                   '<b>Smart Mode Log:</b><br>';
        data.attempts.forEach(a => {
            const label = a.status === 'success' ? '[OK]' : (a.status === '2fa' ? '[2FA]' : '[FAIL]');
            html += `${label} ${a.method} (${a.client}) -> ${a.status}<br>`;
        });
        html += `</div>`;
        log.innerHTML = html;
    } else { log.innerHTML = ''; }

    document.getElementById('results').style.display = 'block';
    showAlert('Token extracted!', 'success');
}

document.getElementById('loginForm').addEventListener('submit', function(e) {
    e.preventDefault();
    const email = document.getElementById('email').value.trim();
    const password = document.getElementById('password').value.trim();
    if (!email || !password) return showAlert('सभी fields भरें', 'error');
    setLoading(true);
    fetch('/login', {
        method: 'POST',
        headers: {'Content-Type':'application/json'},
        body: JSON.stringify({
            email, password,
            smart: document.getElementById('smartMode').checked
        })
    })
    .then(r => r.json())
    .then(d => {
        if (d.success) showResults(d);
        else if (d.requires_2fa) {
            show2FAModal(d);
            showAlert('2FA required — OTP डालें', 'warning');
        } else showAlert(d.error || 'Login failed', 'error');
    })
    .catch(e => showAlert('Network: ' + e, 'error'))
    .finally(() => setLoading(false));
});

document.addEventListener('DOMContentLoaded', () => {
    document.getElementById('otpCode').addEventListener('keypress', e => {
        if (e.key === 'Enter') submitOTP();
    });
});
</script>
</body>
</html>
'''


# ===========================================
# FLASK ROUTES
# ===========================================

@app.route('/')
def index():
    return render_template_string(HTML_TEMPLATE)


@app.route('/login', methods=['POST'])
def login():
    try:
        data = request.get_json()
        email = data.get('email')
        password = data.get('password')
        smart = data.get('smart', True)

        if not email or not password:
            return jsonify({'success': False, 'error': 'Email and password required'})

        if smart:
            extractor = SmartTokenExtractor(email, password)
            result = extractor.extract()
            fb_login_ref = extractor.fb_login
        else:
            fb_login_ref = FacebookLogin(
                uid_phone_mail=email,
                password=password,
                convert_all_tokens=True
            )
            result = fb_login_ref.login()

        if result.get('requires_2fa'):
            session_id = str(uuid.uuid4())
            login_sessions[session_id] = {
                'fb_login': fb_login_ref,
                'data': result,
                'smart': smart,
                'timestamp': time.time(),
            }
            for sid in list(login_sessions.keys()):
                if time.time() - login_sessions[sid]['timestamp'] > 600:
                    del login_sessions[sid]
            result['session_id'] = session_id

        return jsonify(result)

    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})


@app.route('/verify_2fa', methods=['POST'])
def verify_2fa():
    try:
        data = request.get_json()
        session_id = data.get('session_id')
        otp_code = data.get('otp_code')

        if not session_id or not otp_code:
            return jsonify({'success': False, 'error': 'Session ID and OTP required'})
        if session_id not in login_sessions:
            return jsonify({'success': False, 'error': 'Session expired'})

        session_data = login_sessions[session_id]
        fb_login = session_data['fb_login']
        twofa_data = session_data['data']

        data_2fa = {
            'locale': 'vi_VN',
            'format': 'json',
            'email': fb_login.uid_phone_mail,
            'device_id': fb_login.device_id,
            'access_token': fb_login.ACCESS_TOKEN,
            'generate_session_cookies': 'true',
            'generate_machine_id': '1',
            'twofactor_code': otp_code,
            'credentials_type': 'two_factor',
            'error_detail_type': 'button_with_disabled',
            'first_factor': twofa_data['login_first_factor'],
            'password': fb_login.password,
            'userid': twofa_data['uid'],
            'machine_id': twofa_data['login_first_factor']
        }

        response = fb_login.session.post(
            fb_login.API_URL, data=data_2fa, headers=fb_login.headers, timeout=30
        )
        response_json = response.json()

        if 'access_token' in response_json:
            result = fb_login._parse_success_response(response_json)

            # Long-lived conversion (2FA के बाद भी)
            original = result.get('original_token', {}).get('access_token')
            if original:
                try:
                    r = requests.get(
                        "https://graph.facebook.com/oauth/access_token",
                        params={
                            "grant_type": "fb_exchange_token",
                            "client_id": "350685531728",
                            "client_secret": "62f8ce9f74b12f84c123cc23437a4a32",
                            "fb_exchange_token": original,
                        }, timeout=15,
                    )
                    ll = r.json().get("access_token")
                    if ll:
                        result["long_lived_token"] = {
                            "access_token": ll,
                            "note": "60 दिन वैध — 2FA के बाद auto-converted",
                        }
                except Exception:
                    pass

                # Token info
                try:
                    r = requests.get(
                        "https://graph.facebook.com/debug_token",
                        params={
                            "input_token": original,
                            "access_token": "350685531728|62f8ce9f74b12f84c123cc23437a4a32",
                        }, timeout=10,
                    )
                    result["token_info"] = r.json().get("data", {})
                except Exception:
                    pass

            result["smart_mode"] = session_data.get('smart', False)
            result["method_used"] = "2fa"

            if session_id in login_sessions:
                del login_sessions[session_id]
            return jsonify(result)
        else:
            return jsonify({
                'success': False,
                'error': response_json.get('error', {}).get('message', 'OTP failed')
            })

    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})


def cleanup_sessions():
    while True:
        time.sleep(300)
        now = time.time()
        for sid in list(login_sessions.keys()):
            if now - login_sessions[sid]['timestamp'] > 600:
                del login_sessions[sid]

threading.Thread(target=cleanup_sessions, daemon=True).start()


# ===========================================
# MAIN
# ===========================================
if __name__ == '__main__':
    print("=" * 60)
    print("  PRINCE — Smart Token Extractor (New IDs Only)")
    print("=" * 60)
    port = int(os.environ.get("PORT", 5000))
    host = os.environ.get("HOST", "0.0.0.0")
    print(f"\nServer: http://{host}:{port}")
    print("Press Ctrl+C to stop\n")
    app.run(debug=False, host=host, port=port)
