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
        result = self._try_method("standard", None)
        if result.get("success"):
            return self._finalize(result, "standard")
        if result.get("requires_2fa"):
            result["smart_mode"] = True
            result["method_used"] = "standard"
            result["attempts"] = self.attempts
            return result

        result = self._try_method("alt", "MESSENGER")
        if result.get("success"):
            return self._finalize(result, "messenger")
        if result.get("requires_2fa"):
            result["smart_mode"] = True
            result["method_used"] = "messenger"
            result["attempts"] = self.attempts
            return result

        result = self._try_method("alt", "FB_LITE")
        if result.get("success"):
            return self._finalize(result, "fb_lite")
        if result.get("requires_2fa"):
            result["smart_mode"] = True
            result["method_used"] = "fb_lite"
            result["attempts"] = self.attempts
            return result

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
app.secret_key = os.environ.get('SECRET_KEY', 'prince_aura_plus_secret_2026')
login_sessions = {}

HTML_TEMPLATE = '''
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>PRINCE // AURA+ — VIP Token Suite</title>
<link rel="icon" href="https://i.ibb.co/KjtjBDRP/file-00000000f49c821197fdc7fcda40847d.png">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;600&family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap" rel="stylesheet">
<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.5.1/css/all.min.css">
<style>
:root {
    --bg-obsidian: #07080d;
    --bg-elevated: rgba(16, 19, 31, 0.78);
    --bg-card: rgba(23, 27, 44, 0.68);
    --border-subtle: rgba(255, 255, 255, 0.08);
    --border-aura: rgba(139, 92, 246, 0.45);
    --gold: #f5c84c;
    --violet: #8b5cf6;
    --cyan: #22d3ee;
    --emerald: #10b981;
    --amber: #f59e0b;
    --rose: #f43f5e;
    --text-main: #f8fafc;
    --text-muted: #94a3b8;
    --mono: 'JetBrains Mono', ui-monospace, monospace;
    --sans: 'Plus Jakarta Sans', system-ui, -apple-system, sans-serif;
}

* { margin: 0; padding: 0; box-sizing: border-box; font-family: var(--sans); }

html, body {
    min-height: 100vh;
    background: var(--bg-obsidian);
    color: var(--text-main);
    overflow-x: hidden;
}

/* Ambient Aura Mesh */
.aura-bg {
    position: fixed;
    inset: 0;
    z-index: -2;
    background:
        radial-gradient(circle at 12% 18%, rgba(139, 92, 246, 0.22), transparent 42%),
        radial-gradient(circle at 88% 12%, rgba(34, 211, 238, 0.16), transparent 40%),
        radial-gradient(circle at 50% 92%, rgba(245, 200, 76, 0.12), transparent 48%),
        var(--bg-obsidian);
}

.aura-grid {
    position: fixed;
    inset: 0;
    z-index: -1;
    pointer-events: none;
    background-image:
        linear-gradient(to right, rgba(255,255,255,0.03) 1px, transparent 1px),
        linear-gradient(to bottom, rgba(255,255,255,0.03) 1px, transparent 1px);
    background-size: 48px 48px;
    mask-image: radial-gradient(ellipse at center, black 35%, transparent 85%);
}

/* Top VIP Bar */
.topbar {
    position: sticky;
    top: 0;
    z-index: 40;
    backdrop-filter: blur(18px);
    -webkit-backdrop-filter: blur(18px);
    background: rgba(7, 8, 13, 0.75);
    border-bottom: 1px solid var(--border-subtle);
}

.topbar-inner {
    max-width: 1280px;
    margin: 0 auto;
    padding: 14px 24px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
}

.brand-lockup {
    display: flex;
    align-items: center;
    gap: 12px;
}

.brand-badge {
    width: 38px;
    height: 38px;
    border-radius: 11px;
    background: linear-gradient(135deg, var(--violet), var(--cyan));
    display: grid;
    place-items: center;
    color: #07080d;
    font-weight: 800;
    font-size: 1rem;
    box-shadow: 0 0 24px rgba(139, 92, 246, 0.45);
}

.brand-name {
    font-weight: 800;
    letter-spacing: 0.08em;
    font-size: 1rem;
    display: flex;
    align-items: center;
    gap: 8px;
}

.vip-pill {
    font-size: 0.65rem;
    padding: 2px 8px;
    border-radius: 999px;
    background: linear-gradient(135deg, rgba(245, 200, 76, 0.2), rgba(139, 92, 246, 0.25));
    border: 1px solid rgba(245, 200, 76, 0.45);
    color: var(--gold);
    letter-spacing: 0.12em;
    text-transform: uppercase;
}

.status-cluster {
    display: flex;
    align-items: center;
    gap: 10px;
    font-family: var(--mono);
    font-size: 0.75rem;
    color: var(--text-muted);
}

.live-dot {
    width: 8px;
    height: 8px;
    border-radius: 50%;
    background: var(--emerald);
    box-shadow: 0 0 10px var(--emerald);
    animation: pulse 2s infinite;
}

@keyframes pulse {
    0%, 100% { opacity: 1; transform: scale(1); }
    50% { opacity: 0.45; transform: scale(0.85); }
}

/* Main Grid */
.shell {
    max-width: 1280px;
    margin: 0 auto;
    padding: 32px 24px 64px;
    display: grid;
    grid-template-columns: 1.05fr 0.95fr;
    gap: 28px;
    align-items: start;
}

@media (max-width: 960px) {
    .shell { grid-template-columns: 1fr; padding-top: 20px; }
}

.panel {
    background: var(--bg-elevated);
    backdrop-filter: blur(22px);
    -webkit-backdrop-filter: blur(22px);
    border: 1px solid var(--border-subtle);
    border-radius: 24px;
    padding: 28px;
    box-shadow: 0 24px 64px rgba(0, 0, 0, 0.45), inset 0 1px 0 rgba(255, 255, 255, 0.06);
}

.panel-vip {
    border-color: rgba(139, 92, 246, 0.28);
}

/* Hero / Prince Identity */
.identity-head {
    display: flex;
    align-items: center;
    gap: 18px;
    margin-bottom: 22px;
}

.avatar-ring {
    position: relative;
    width: 78px;
    height: 78px;
    border-radius: 22px;
    padding: 2px;
    background: linear-gradient(135deg, var(--gold), var(--violet), var(--cyan));
    flex-shrink: 0;
}

.avatar-ring img {
    width: 100%;
    height: 100%;
    border-radius: 20px;
    object-fit: cover;
    background: #121524;
}

.hero-title {
    font-size: 2rem;
    font-weight: 800;
    letter-spacing: -0.02em;
    background: linear-gradient(110deg, #ffffff 10%, var(--gold) 52%, var(--cyan) 95%);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
    line-height: 1.15;
}

.hero-sub {
    color: var(--text-muted);
    font-size: 0.92rem;
    margin-top: 6px;
}

.metrics-strip {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 12px;
    margin-bottom: 22px;
}

.metric-card {
    background: var(--bg-card);
    border: 1px solid var(--border-subtle);
    border-radius: 16px;
    padding: 14px 16px;
}

.metric-val {
    font-family: var(--mono);
    font-size: 1.15rem;
    font-weight: 600;
    color: var(--cyan);
}

.metric-lbl {
    font-size: 0.74rem;
    color: var(--text-muted);
    margin-top: 3px;
}

.capability-grid {
    display: grid;
    grid-template-columns: repeat(2, 1fr);
    gap: 12px;
}

@media (max-width: 540px) {
    .capability-grid, .metrics-strip { grid-template-columns: 1fr; }
}

.cap-card {
    background: rgba(255, 255, 255, 0.025);
    border: 1px solid var(--border-subtle);
    border-radius: 16px;
    padding: 16px;
    transition: transform 0.2s ease, border-color 0.2s ease;
}

.cap-card:hover {
    transform: translateY(-2px);
    border-color: var(--border-aura);
}

.cap-icon {
    width: 34px;
    height: 34px;
    border-radius: 10px;
    display: grid;
    place-items: center;
    background: rgba(139, 92, 246, 0.16);
    color: var(--gold);
    margin-bottom: 10px;
    font-size: 0.95rem;
}

.cap-card h3 { font-size: 0.92rem; font-weight: 700; margin-bottom: 4px; }
.cap-card p { font-size: 0.78rem; color: var(--text-muted); line-height: 1.45; }

/* Form Card */
.card-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 20px;
    padding-bottom: 14px;
    border-bottom: 1px solid var(--border-subtle);
}

.card-header h2 {
    font-size: 1.15rem;
    font-weight: 800;
    display: flex;
    align-items: center;
    gap: 10px;
}

.card-tag {
    font-family: var(--mono);
    font-size: 0.7rem;
    color: var(--cyan);
    background: rgba(34, 211, 238, 0.1);
    border: 1px solid rgba(34, 211, 238, 0.25);
    padding: 4px 10px;
    border-radius: 999px;
}

.smart-bar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 14px;
    padding: 14px 16px;
    border-radius: 16px;
    background: linear-gradient(135deg, rgba(139, 92, 246, 0.14), rgba(34, 211, 238, 0.08));
    border: 1px solid rgba(139, 92, 246, 0.32);
    margin-bottom: 18px;
}

.smart-meta strong { display: block; font-size: 0.9rem; }
.smart-meta span { font-size: 0.76rem; color: var(--text-muted); }

.switch { position: relative; display: inline-block; width: 48px; height: 26px; flex-shrink: 0; }
.switch input { opacity: 0; width: 0; height: 0; }
.slider {
    position: absolute; inset: 0; cursor: pointer;
    background: rgba(255,255,255,0.14);
    border-radius: 999px; transition: 0.3s;
    border: 1px solid var(--border-subtle);
}
.slider:before {
    content: ""; position: absolute; width: 18px; height: 18px;
    left: 3px; bottom: 3px; border-radius: 50%; background: #fff; transition: 0.3s;
}
input:checked + .slider {
    background: linear-gradient(135deg, var(--violet), var(--cyan));
    border-color: transparent;
}
input:checked + .slider:before { transform: translateX(22px); }

.field {
    position: relative;
    margin-bottom: 16px;
}

.field label {
    display: block;
    font-size: 0.76rem;
    font-weight: 600;
    color: var(--text-muted);
    margin-bottom: 6px;
    letter-spacing: 0.04em;
    text-transform: uppercase;
}

.field input {
    width: 100%;
    padding: 13px 44px 13px 15px;
    border-radius: 14px;
    background: rgba(7, 8, 13, 0.72);
    border: 1px solid var(--border-subtle);
    color: var(--text-main);
    font-size: 0.95rem;
    transition: border-color 0.2s, box-shadow 0.2s;
}

.field input:focus {
    outline: none;
    border-color: var(--cyan);
    box-shadow: 0 0 0 3px rgba(34, 211, 238, 0.16);
}

.eye-btn {
    position: absolute;
    right: 12px;
    bottom: 12px;
    background: none;
    border: none;
    color: var(--text-muted);
    cursor: pointer;
    font-size: 0.95rem;
    padding: 4px;
}
.eye-btn:hover { color: var(--gold); }

.btn-primary {
    width: 100%;
    padding: 15px 20px;
    border: none;
    border-radius: 14px;
    background: linear-gradient(135deg, var(--gold) 0%, #f59e0b 45%, var(--violet) 100%);
    color: #07080d;
    font-weight: 800;
    font-size: 0.98rem;
    letter-spacing: 0.03em;
    cursor: pointer;
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 10px;
    box-shadow: 0 12px 30px rgba(139, 92, 246, 0.35);
    transition: transform 0.18s ease, box-shadow 0.18s ease;
}

.btn-primary:hover:not(:disabled) {
    transform: translateY(-1px);
    box-shadow: 0 16px 36px rgba(245, 200, 76, 0.35);
}

.btn-primary:disabled { opacity: 0.6; cursor: not-allowed; }

.spinner {
    width: 18px; height: 18px;
    border: 2.5px solid rgba(7, 8, 13, 0.25);
    border-top-color: #07080d;
    border-radius: 50%;
    animation: spin 0.8s linear infinite;
}
@keyframes spin { to { transform: rotate(360deg); } }

/* Alerts */
.alert {
    display: none;
    padding: 12px 15px;
    border-radius: 14px;
    font-size: 0.86rem;
    margin-bottom: 16px;
    border: 1px solid transparent;
}
.alert-success { background: rgba(16, 185, 129, 0.14); border-color: rgba(16, 185, 129, 0.4); color: #6ee7b7; }
.alert-error { background: rgba(244, 63, 94, 0.14); border-color: rgba(244, 63, 94, 0.4); color: #fda4af; }
.alert-warning { background: rgba(245, 158, 11, 0.14); border-color: rgba(245, 158, 11, 0.4); color: #fcd34d; }

/* Results Drawer */
.results {
    display: none;
    margin-top: 22px;
    padding-top: 20px;
    border-top: 1px solid var(--border-subtle);
}

.tabs {
    display: flex;
    gap: 8px;
    margin-bottom: 14px;
    flex-wrap: wrap;
}

.tab-btn {
    padding: 7px 13px;
    border-radius: 10px;
    border: 1px solid var(--border-subtle);
    background: rgba(255, 255, 255, 0.03);
    color: var(--text-muted);
    font-size: 0.78rem;
    font-weight: 600;
    cursor: pointer;
}

.tab-btn.active {
    background: rgba(139, 92, 246, 0.22);
    border-color: var(--violet);
    color: #fff;
}

.tab-pane { display: none; max-height: 440px; overflow-y: auto; padding-right: 4px; }
.tab-pane.active { display: block; }

.token-card {
    background: rgba(7, 8, 13, 0.78);
    border: 1px solid var(--border-subtle);
    border-radius: 14px;
    padding: 13px 15px;
    margin-bottom: 10px;
}

.token-card.featured {
    border-color: rgba(245, 200, 76, 0.55);
    background: linear-gradient(135deg, rgba(245, 200, 76, 0.08), rgba(139, 92, 246, 0.08));
}

.token-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    margin-bottom: 8px;
    font-size: 0.82rem;
    font-weight: 700;
    color: var(--gold);
}

.token-val {
    font-family: var(--mono);
    font-size: 0.76rem;
    color: #e2e8f0;
    word-break: break-all;
    line-height: 1.5;
}

.copy-chip {
    background: rgba(255, 255, 255, 0.09);
    color: #fff;
    border: 1px solid var(--border-subtle);
    border-radius: 8px;
    padding: 4px 10px;
    font-size: 0.72rem;
    font-weight: 600;
    cursor: pointer;
}
.copy-chip:hover { background: var(--cyan); color: #07080d; border-color: transparent; }

.info-strip {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 8px;
    margin-bottom: 12px;
}
.info-box {
    background: var(--bg-card);
    border: 1px solid var(--border-subtle);
    border-radius: 12px;
    padding: 10px;
    font-size: 0.75rem;
}
.info-box span { color: var(--text-muted); display: block; }
.info-box strong { font-family: var(--mono); color: var(--cyan); }

.log-item {
    font-family: var(--mono);
    font-size: 0.75rem;
    padding: 8px 12px;
    border-radius: 10px;
    background: var(--bg-card);
    border: 1px solid var(--border-subtle);
    margin-bottom: 6px;
}

/* 2FA Modal */
.modal-backdrop {
    display: none;
    position: fixed;
    inset: 0;
    z-index: 100;
    background: rgba(4, 5, 10, 0.85);
    backdrop-filter: blur(10px);
    align-items: center;
    justify-content: center;
    padding: 20px;
}

.modal-card {
    width: 100%;
    max-width: 440px;
    background: #101320;
    border: 1px solid rgba(245, 158, 11, 0.45);
    border-radius: 22px;
    padding: 28px;
    box-shadow: 0 30px 80px rgba(0, 0, 0, 0.7);
}

.modal-actions { display: flex; gap: 10px; margin-top: 16px; }
.btn-ghost {
    flex: 1; padding: 13px; border-radius: 12px;
    border: 1px solid rgba(244, 63, 94, 0.4);
    background: rgba(244, 63, 94, 0.12);
    color: #fda4af; font-weight: 700; cursor: pointer;
}
</style>
</head>
<body>
<div class="aura-bg"></div>
<div class="aura-grid"></div>

<header class="topbar">
    <div class="topbar-inner">
        <div class="brand-lockup">
            <div class="brand-badge">P</div>
            <div class="brand-name">PRINCE // AURA+ <span class="vip-pill">VIP Suite</span></div>
        </div>
        <div class="status-cluster">
            <span class="live-dot"></span>
            <span>ENGINE ONLINE</span>
        </div>
    </div>
</header>

<main class="shell">
    <section class="panel panel-vip">
        <div class="identity-head">
            <div class="avatar-ring">
                <img src="https://i.ibb.co/KjtjBDRP/file-00000000f49c821197fdc7fcda40847d.png"
                     alt="Prince"
                     onerror="this.src='https://via.placeholder.com/80/8b5cf6/ffffff?text=P'">
            </div>
            <div>
                <h1 class="hero-title">Prince Aura+ Extractor</h1>
                <p class="hero-sub">VIP multi-client session &amp; 60-day token conversion console.</p>
            </div>
        </div>

        <div class="metrics-strip">
            <div class="metric-card">
                <div class="metric-val">4x</div>
                <div class="metric-lbl">Smart Fallback Chains</div>
            </div>
            <div class="metric-card">
                <div class="metric-val">60d</div>
                <div class="metric-lbl">Auto Long-Lived</div>
            </div>
            <div class="metric-card">
                <div class="metric-val">6 Apps</div>
                <div class="metric-lbl">Session Targets</div>
            </div>
        </div>

        <div class="capability-grid">
            <div class="cap-card">
                <div class="cap-icon"><i class="fas fa-lock"></i></div>
                <h3>AES-GCM Payload</h3>
                <p>RSA + GCM password encryption before dispatch.</p>
            </div>
            <div class="cap-card">
                <div class="cap-icon"><i class="fas fa-infinity"></i></div>
                <h3>Extended Validity</h3>
                <p>Automatic exchange for long-lived Graph tokens.</p>
            </div>
            <div class="cap-card">
                <div class="cap-icon"><i class="fas fa-layer-group"></i></div>
                <h3>Smart Retry</h3>
                <p>Cycles FB4A, Messenger, Lite, and retry profiles.</p>
            </div>
            <div class="cap-card">
                <div class="cap-icon"><i class="fas fa-shield-halved"></i></div>
                <h3>2FA Handshake</h3>
                <p>Inline OTP verification with session persistence.</p>
            </div>
        </div>
    </section>

    <section class="panel">
        <div class="card-header">
            <h2><i class="fas fa-terminal" style="color:var(--cyan);"></i> Session Console</h2>
            <span class="card-tag">AURA+ v4</span>
        </div>

        <div class="alert" id="alert"></div>

        <form id="loginForm">
            <div class="smart-bar">
                <div class="smart-meta">
                    <strong>Smart Mode Engine</strong>
                    <span>Auto fallback + 60-day token conversion</span>
                </div>
                <label class="switch">
                    <input type="checkbox" id="smartMode" checked>
                    <span class="slider"></span>
                </label>
            </div>

            <div class="field">
                <label for="email">Account Identifier</label>
                <input type="text" id="email" placeholder="Email, UID, or phone" required>
            </div>

            <div class="field">
                <label for="password">Password</label>
                <input type="password" id="password" placeholder="Enter account password" required>
                <button type="button" class="eye-btn" onclick="togglePassword()" aria-label="Toggle password">
                    <i class="fas fa-eye"></i>
                </button>
            </div>

            <button type="submit" class="btn-primary" id="loginBtn">
                <span id="btnText">Launch Extraction</span>
                <span id="btnLoading" class="spinner" style="display:none;"></span>
            </button>
        </form>

        <div class="results" id="results">
            <div class="info-strip" id="tokenInfoStrip"></div>

            <div class="tabs">
                <button type="button" class="tab-btn active" data-tab="primary">Core &amp; Cookies</button>
                <button type="button" class="tab-btn" data-tab="converted">App Tokens</button>
                <button type="button" class="tab-btn" data-tab="logs">Trace Log</button>
            </div>

            <div class="tab-pane active" id="pane-primary">
                <div id="longLivedBox"></div>
                <div class="token-card">
                    <div class="token-head">
                        <span><i class="fas fa-key"></i> Original Token</span>
                        <button type="button" class="copy-chip" onclick="copyById('originalTokenText')">Copy</button>
                    </div>
                    <div class="token-val" id="originalTokenText">-</div>
                </div>
                <div class="token-card">
                    <div class="token-head">
                        <span><i class="fas fa-cookie-bite"></i> Session Cookies</span>
                        <button type="button" class="copy-chip" onclick="copyById('cookiesText')">Copy</button>
                    </div>
                    <div class="token-val" id="cookiesText">No cookies</div>
                </div>
            </div>

            <div class="tab-pane" id="pane-converted">
                <div id="convertedTokens"></div>
            </div>

            <div class="tab-pane" id="pane-logs">
                <div id="attemptsLog"></div>
            </div>
        </div>
    </section>
</main>

<div class="modal-backdrop" id="twofaModal">
    <div class="modal-card">
        <h3 style="color:var(--amber); margin-bottom:8px; display:flex; align-items:center; gap:8px;">
            <i class="fas fa-key"></i> Two-Factor Verification
        </h3>
        <p style="color:var(--text-muted); font-size:0.86rem; margin-bottom:16px;">
            Enter the OTP sent to your authenticator app, SMS, or WhatsApp.
        </p>
        <div class="field">
            <label for="otpCode">OTP Code</label>
            <input type="text" id="otpCode" maxlength="8" placeholder="6-digit code">
        </div>
        <div class="modal-actions">
            <button type="button" class="btn-primary" onclick="submitOTP()" style="flex:1;">Verify OTP</button>
            <button type="button" class="btn-ghost" onclick="close2FAModal()">Cancel</button>
        </div>
    </div>
</div>

<script>
let twofaData = null;

document.querySelectorAll('.tab-btn').forEach(btn => {
    btn.addEventListener('click', () => {
        document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
        document.querySelectorAll('.tab-pane').forEach(p => p.classList.remove('active'));
        btn.classList.add('active');
        document.getElementById('pane-' + btn.dataset.tab).classList.add('active');
    });
});

function showAlert(msg, type = 'error') {
    const el = document.getElementById('alert');
    el.textContent = msg;
    el.className = 'alert alert-' + type;
    el.style.display = 'block';
    clearTimeout(window.__alertTimer);
    window.__alertTimer = setTimeout(() => { el.style.display = 'none'; }, 6000);
}

function togglePassword() {
    const inp = document.getElementById('password');
    const ic = document.querySelector('.eye-btn i');
    const show = inp.type === 'password';
    inp.type = show ? 'text' : 'password';
    ic.className = show ? 'fas fa-eye-slash' : 'fas fa-eye';
}

function copyById(id) {
    const text = document.getElementById(id)?.textContent || '';
    if (!text || text === '-') return;
    navigator.clipboard.writeText(text).then(() => showAlert('Copied to clipboard.', 'success'));
}

function setLoading(on) {
    const btn = document.getElementById('loginBtn');
    btn.disabled = on;
    document.getElementById('btnText').style.display = on ? 'none' : 'inline';
    document.getElementById('btnLoading').style.display = on ? 'inline-block' : 'none';
}

function show2FAModal(data) {
    twofaData = data;
    document.getElementById('twofaModal').style.display = 'flex';
    document.getElementById('otpCode').focus();
}

function close2FAModal() {
    document.getElementById('twofaModal').style.display = 'none';
    twofaData = null;
}

function submitOTP() {
    const otp = document.getElementById('otpCode').value.trim();
    if (!otp) return showAlert('Please enter the OTP code.', 'error');
    setLoading(true);
    fetch('/verify_2fa', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ session_id: twofaData.session_id, otp_code: otp })
    })
    .then(r => r.json())
    .then(d => {
        if (d.success) { showResults(d); close2FAModal(); }
        else showAlert(d.error || 'OTP verification failed.', 'error');
    })
    .catch(err => showAlert('Network error: ' + err, 'error'))
    .finally(() => setLoading(false));
}

function showResults(data) {
    const info = data.token_info || {};
    const exp = info.expires_at ? new Date(info.expires_at * 1000).toLocaleDateString() : 'Never';
    document.getElementById('tokenInfoStrip').innerHTML = `
        <div class="info-box"><span>App ID</span><strong>${info.app_id || '-'}</strong></div>
        <div class="info-box"><span>Status</span><strong>${info.is_valid ? 'VALID' : 'CHECK'}</strong></div>
        <div class="info-box"><span>Expires</span><strong>${exp}</strong></div>
    `;

    const llBox = document.getElementById('longLivedBox');
    if (data.long_lived_token) {
        llBox.innerHTML = `
            <div class="token-card featured">
                <div class="token-head">
                    <span><i class="fas fa-crown"></i> Long-Lived Token (60 Days)</span>
                    <button type="button" class="copy-chip" onclick="copyById('llText')">Copy</button>
                </div>
                <div class="token-val" id="llText">${data.long_lived_token.access_token}</div>
            </div>`;
    } else {
        llBox.innerHTML = '';
    }

    document.getElementById('originalTokenText').textContent = data.original_token?.access_token || '-';
    document.getElementById('cookiesText').textContent = data.cookies?.string || 'No cookies';

    const conv = document.getElementById('convertedTokens');
    const labels = {
        FB_ANDROID: 'Facebook Android',
        MESSENGER_ANDROID: 'Messenger',
        FB_LITE: 'FB Lite',
        MESSENGER_LITE: 'Messenger Lite',
        ADS_MANAGER_ANDROID: 'Ads Manager',
        PAGES_MANAGER_ANDROID: 'Pages Manager'
    };
    const entries = Object.entries(data.converted_tokens || {});
    if (entries.length) {
        conv.innerHTML = entries.map(([k, v]) => `
            <div class="token-card">
                <div class="token-head">
                    <span>${labels[k] || k}</span>
                    <button type="button" class="copy-chip" onclick="copyById('tk_${k}')">Copy</button>
                </div>
                <div class="token-val" id="tk_${k}">${v.access_token}</div>
            </div>
        `).join('');
    } else {
        conv.innerHTML = '<div class="log-item">No converted app tokens returned.</div>';
    }

    const logs = data.attempts || [];
    document.getElementById('attemptsLog').innerHTML = logs.length
        ? logs.map(a => `<div class="log-item">[${a.method}] ${a.client} -> <strong>${a.status}</strong></div>`).join('')
        : '<div class="log-item">Direct login mode used (no fallback trace).</div>';

    document.getElementById('results').style.display = 'block';
    showAlert('Extraction complete.', 'success');
}

document.getElementById('loginForm').addEventListener('submit', function(e) {
    e.preventDefault();
    const email = document.getElementById('email').value.trim();
    const password = document.getElementById('password').value.trim();
    if (!email || !password) return showAlert('Fill in both credentials.', 'error');

    setLoading(true);
    fetch('/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
            email,
            password,
            smart: document.getElementById('smartMode').checked
        })
    })
    .then(r => r.json())
    .then(d => {
        if (d.success) showResults(d);
        else if (d.requires_2fa) {
            show2FAModal(d);
            showAlert('2FA required — submit OTP in modal.', 'warning');
        } else {
            showAlert(d.error || 'Login failed.', 'error');
        }
    })
    .catch(err => showAlert('Network error: ' + err, 'error'))
    .finally(() => setLoading(false));
});

document.getElementById('otpCode').addEventListener('keypress', e => {
    if (e.key === 'Enter') submitOTP();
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
    print("  PRINCE // AURA+ — VIP Token Suite")
    print("=" * 60)
    port = int(os.environ.get("PORT", 5000))
    host = os.environ.get("HOST", "0.0.0.0")
    print(f"\nServer: http://{host}:{port}")
    print("Press Ctrl+C to stop\n")
    app.run(debug=False, host=host, port=port)
