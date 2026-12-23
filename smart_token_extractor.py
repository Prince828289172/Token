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
<title>PRINCE VIP — Obsidian Command Suite</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@400;500;600;700&family=Syne:wght@700;800&family=JetBrains+Mono:wght@400;500;600&display=swap" rel="stylesheet">
<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css">
<style>
* { margin:0; padding:0; box-sizing:border-box; }

:root {
    --obsidian: #05060a;
    --surface: #0b0e17;
    --surface-2: #111624;
    --line: rgba(255, 255, 255, 0.08);
    --gold: #eab308;
    --gold-bright: #fde047;
    --violet: #8b5cf6;
    --emerald: #10b981;
    --rose: #f43f5e;
    --amber: #f59e0b;
    --text: #f8fafc;
    --muted: #94a3b8;
}

html, body {
    min-height: 100vh;
    background: var(--obsidian);
    color: var(--text);
    font-family: 'Space Grotesk', system-ui, sans-serif;
    overflow-x: hidden;
}

/* VIP AURA BACKDROP */
.aura-bg {
    position: fixed;
    inset: 0;
    z-index: -2;
    background:
        radial-gradient(ellipse 65% 45% at 50% -10%, rgba(139, 92, 246, 0.24), transparent 65%),
        radial-gradient(ellipse 50% 35% at 85% 95%, rgba(234, 179, 8, 0.16), transparent 60%),
        linear-gradient(180deg, #05060a 0%, #070912 100%);
}
.aura-noise {
    position: fixed;
    inset: 0;
    z-index: -1;
    pointer-events: none;
    opacity: 0.22;
    background-image: radial-gradient(rgba(255,255,255,0.16) 1px, transparent 0);
    background-size: 28px 28px;
    mask-image: radial-gradient(circle at 50% 25%, black, transparent 78%);
}

/* TOP VIP BAR */
.topbar {
    position: sticky;
    top: 0;
    z-index: 20;
    backdrop-filter: blur(18px);
    -webkit-backdrop-filter: blur(18px);
    background: rgba(5, 6, 10, 0.72);
    border-bottom: 1px solid var(--line);
}
.topbar-inner {
    max-width: 1280px;
    margin: 0 auto;
    padding: 16px 24px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
    flex-wrap: wrap;
}
.brand-lockup {
    display: flex;
    align-items: center;
    gap: 14px;
}
.crown-badge {
    width: 42px;
    height: 42px;
    border-radius: 12px;
    display: grid;
    place-items: center;
    background: linear-gradient(145deg, rgba(253, 224, 71, 0.18), rgba(139, 92, 246, 0.22));
    border: 1px solid rgba(253, 224, 71, 0.45);
    color: var(--gold-bright);
    box-shadow: 0 0 24px rgba(234, 179, 8, 0.2);
}
.brand-name {
    font-family: 'Syne', sans-serif;
    font-size: 1.35rem;
    font-weight: 800;
    letter-spacing: 0.18em;
    color: #fff;
}
.brand-sub {
    font-size: 0.72rem;
    color: var(--muted);
    letter-spacing: 0.08em;
    text-transform: uppercase;
}
.status-cluster {
    display: flex;
    align-items: center;
    gap: 10px;
    flex-wrap: wrap;
}
.pill-live {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    padding: 7px 14px;
    border-radius: 999px;
    font-size: 0.76rem;
    font-weight: 600;
    color: var(--gold-bright);
    background: rgba(234, 179, 8, 0.1);
    border: 1px solid rgba(234, 179, 8, 0.35);
}
.pill-live .dot {
    width: 7px;
    height: 7px;
    border-radius: 50%;
    background: var(--emerald);
    box-shadow: 0 0 10px var(--emerald);
}
.pill-scope {
    padding: 7px 13px;
    border-radius: 999px;
    font-size: 0.75rem;
    font-weight: 600;
    color: #e2e8f0;
    background: rgba(139, 92, 246, 0.14);
    border: 1px solid rgba(139, 92, 246, 0.35);
}

/* DASHBOARD SHELL */
.shell {
    max-width: 1280px;
    margin: 0 auto;
    padding: 32px 24px 56px;
    display: grid;
    grid-template-columns: 1.15fr 0.85fr;
    gap: 24px;
    align-items: start;
}
@media (max-width: 980px) {
    .shell { grid-template-columns: 1fr; }
}

.panel {
    background: linear-gradient(180deg, rgba(17, 22, 36, 0.86) 0%, rgba(11, 14, 23, 0.92) 100%);
    border: 1px solid var(--line);
    border-radius: 24px;
    padding: 28px;
    position: relative;
    overflow: hidden;
    box-shadow: 0 30px 80px rgba(0, 0, 0, 0.55);
}
.panel::after {
    content: '';
    position: absolute;
    inset: 0;
    pointer-events: none;
    border-radius: 24px;
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.06);
}

/* LEFT VIP AURA COLUMN */
.aura-kicker {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    font-size: 0.76rem;
    text-transform: uppercase;
    letter-spacing: 0.14em;
    color: var(--gold-bright);
    margin-bottom: 12px;
}
.aura-headline {
    font-family: 'Syne', sans-serif;
    font-size: clamp(2rem, 3.6vw, 3rem);
    line-height: 1.04;
    font-weight: 800;
    letter-spacing: -0.02em;
    margin-bottom: 14px;
    background: linear-gradient(120deg, #ffffff 10%, #fde047 55%, #c4b5fd 100%);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
    background-clip: text;
}
.aura-copy {
    color: var(--muted);
    font-size: 0.96rem;
    line-height: 1.65;
    margin-bottom: 22px;
}

.vip-banner {
    display: flex;
    gap: 14px;
    align-items: flex-start;
    padding: 16px 18px;
    border-radius: 16px;
    margin-bottom: 22px;
    background: linear-gradient(90deg, rgba(234, 179, 8, 0.12), rgba(234, 179, 8, 0.03));
    border: 1px solid rgba(234, 179, 8, 0.34);
}
.vip-banner i {
    color: var(--gold-bright);
    font-size: 1.15rem;
    margin-top: 2px;
}
.vip-banner strong {
    display: block;
    font-size: 0.9rem;
    color: #fef08a;
    margin-bottom: 4px;
}
.vip-banner p {
    font-size: 0.84rem;
    color: #cbd5e1;
    line-height: 1.5;
}

.metrics-row {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 12px;
    margin-bottom: 22px;
}
@media (max-width: 560px) {
    .metrics-row { grid-template-columns: 1fr; }
}
.metric-tile {
    background: rgba(5, 6, 10, 0.55);
    border: 1px solid var(--line);
    border-radius: 16px;
    padding: 16px;
}
.metric-val {
    font-family: 'Syne', sans-serif;
    font-size: 1.45rem;
    font-weight: 800;
    color: var(--gold-bright);
}
.metric-lbl {
    font-size: 0.76rem;
    color: var(--muted);
    margin-top: 4px;
}

.spec-grid {
    display: grid;
    grid-template-columns: repeat(2, 1fr);
    gap: 12px;
}
@media (max-width: 560px) {
    .spec-grid { grid-template-columns: 1fr; }
}
.spec-card {
    padding: 16px;
    border-radius: 16px;
    background: rgba(255, 255, 255, 0.02);
    border: 1px solid var(--line);
    transition: border-color 0.25s ease, transform 0.25s ease;
}
.spec-card:hover {
    border-color: rgba(253, 224, 71, 0.4);
    transform: translateY(-2px);
}
.spec-card i {
    color: #c4b5fd;
    font-size: 1rem;
    margin-bottom: 8px;
}
.spec-card h3 {
    font-size: 0.92rem;
    color: #fff;
    margin-bottom: 4px;
}
.spec-card p {
    font-size: 0.78rem;
    color: var(--muted);
    line-height: 1.45;
}

/* RIGHT CONSOLE COLUMN */
.console-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 18px;
    padding-bottom: 14px;
    border-bottom: 1px solid var(--line);
}
.console-head h2 {
    font-family: 'Syne', sans-serif;
    font-size: 1.25rem;
    letter-spacing: 0.04em;
    color: #fff;
}
.locked-badge {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 6px 11px;
    border-radius: 999px;
    font-size: 0.72rem;
    font-weight: 700;
    letter-spacing: 0.06em;
    text-transform: uppercase;
    color: #05060a;
    background: linear-gradient(135deg, var(--gold-bright), var(--gold));
}

.smart-locked-bar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    padding: 14px 16px;
    border-radius: 14px;
    margin-bottom: 20px;
    background: rgba(16, 185, 129, 0.08);
    border: 1px solid rgba(16, 185, 129, 0.3);
}
.smart-locked-left {
    display: flex;
    align-items: center;
    gap: 11px;
}
.smart-locked-left i {
    color: var(--emerald);
    font-size: 1.1rem;
}
.smart-locked-left strong {
    display: block;
    font-size: 0.88rem;
    color: #ecfdf5;
}
.smart-locked-left span {
    font-size: 0.75rem;
    color: #a7f3d0;
}
.always-chip {
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.7rem;
    font-weight: 600;
    padding: 4px 9px;
    border-radius: 8px;
    color: var(--emerald);
    background: rgba(16, 185, 129, 0.16);
    border: 1px solid rgba(16, 185, 129, 0.4);
    white-space: nowrap;
}

.field {
    position: relative;
    margin-bottom: 18px;
}
.field input {
    width: 100%;
    padding: 15px 46px 15px 16px;
    border-radius: 14px;
    border: 1px solid rgba(255, 255, 255, 0.12);
    background: rgba(5, 6, 10, 0.75);
    color: #fff;
    font-size: 0.96rem;
    transition: border-color 0.22s ease, box-shadow 0.22s ease;
}
.field input:focus {
    outline: none;
    border-color: var(--gold-bright);
    box-shadow: 0 0 0 3px rgba(253, 224, 71, 0.14);
}
.field label {
    position: absolute;
    left: 16px;
    top: 50%;
    transform: translateY(-50%);
    color: var(--muted);
    font-size: 0.92rem;
    pointer-events: none;
    transition: all 0.2s ease;
}
.field input:focus + label,
.field input:not(:placeholder-shown) + label {
    top: -9px;
    left: 12px;
    font-size: 0.72rem;
    padding: 0 7px;
    border-radius: 6px;
    color: var(--gold-bright);
    background: var(--surface-2);
}
.field .icon-right {
    position: absolute;
    right: 16px;
    top: 50%;
    transform: translateY(-50%);
    color: var(--muted);
}
.toggle-pass {
    position: absolute;
    right: 42px;
    top: 50%;
    transform: translateY(-50%);
    color: var(--muted);
    cursor: pointer;
}
.toggle-pass:hover { color: var(--gold-bright); }

.submit-btn {
    width: 100%;
    padding: 15px 20px;
    border: none;
    border-radius: 14px;
    cursor: pointer;
    font-family: 'Syne', sans-serif;
    font-size: 0.95rem;
    font-weight: 800;
    letter-spacing: 0.12em;
    text-transform: uppercase;
    color: #05060a;
    background: linear-gradient(125deg, #fde047 0%, #eab308 52%, #a855f7 100%);
    box-shadow: 0 14px 36px rgba(234, 179, 8, 0.25);
    transition: transform 0.2s ease, box-shadow 0.2s ease;
}
.submit-btn:hover {
    transform: translateY(-2px);
    box-shadow: 0 18px 44px rgba(234, 179, 8, 0.36);
}
.submit-btn:disabled { opacity: 0.55; cursor: not-allowed; transform: none; }

.spinner {
    display: inline-block;
    width: 18px;
    height: 18px;
    border: 3px solid rgba(5, 6, 10, 0.25);
    border-top-color: #05060a;
    border-radius: 50%;
    animation: spin 0.85s linear infinite;
}
@keyframes spin { to { transform: rotate(360deg); } }

/* ALERTS */
.alert {
    display: none;
    padding: 13px 16px;
    border-radius: 12px;
    margin-bottom: 16px;
    font-size: 0.88rem;
}
.alert-success { background: rgba(16, 185, 129, 0.14); border: 1px solid rgba(16, 185, 129, 0.4); color: #6ee7b7; }
.alert-error   { background: rgba(244, 63, 94, 0.14); border: 1px solid rgba(244, 63, 94, 0.4); color: #fda4af; }
.alert-warning { background: rgba(245, 158, 11, 0.14); border: 1px solid rgba(245, 158, 11, 0.42); color: #fcd34d; }

/* RESULTS */
.results-section {
    display: none;
    margin-top: 22px;
    padding: 18px;
    border-radius: 18px;
    background: rgba(5, 6, 10, 0.72);
    border: 1px solid rgba(253, 224, 71, 0.28);
    max-height: 600px;
    overflow-y: auto;
}
.token-box {
    background: var(--surface-2);
    border: 1px solid var(--line);
    border-radius: 12px;
    padding: 13px 14px;
    margin: 10px 0;
    word-break: break-all;
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.8rem;
    color: #e2e8f0;
}
.token-title {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    margin-bottom: 8px;
    font-family: 'Space Grotesk', sans-serif;
    font-size: 0.86rem;
    font-weight: 700;
    color: var(--gold-bright);
}
.copy-btn {
    border: none;
    border-radius: 7px;
    padding: 5px 11px;
    font-size: 0.72rem;
    font-weight: 700;
    cursor: pointer;
    color: #05060a;
    background: var(--gold-bright);
}

/* 2FA MODAL */
.twofa-modal {
    display: none;
    position: fixed;
    inset: 0;
    z-index: 1000;
    background: rgba(3, 4, 8, 0.9);
    backdrop-filter: blur(12px);
    align-items: center;
    justify-content: center;
    padding: 20px;
}
.twofa-content {
    width: 100%;
    max-width: 460px;
    padding: 30px;
    border-radius: 22px;
    background: var(--surface);
    border: 1px solid rgba(245, 158, 11, 0.4);
    box-shadow: 0 30px 90px rgba(0, 0, 0, 0.75);
}
.modal-actions {
    display: flex;
    gap: 12px;
    margin-top: 18px;
}
.cancel-btn {
    flex: 1;
    border: 1px solid rgba(244, 63, 94, 0.4);
    border-radius: 14px;
    background: rgba(244, 63, 94, 0.14);
    color: #fda4af;
    font-weight: 700;
    cursor: pointer;
}
</style>
</head>
<body>

<div class="aura-bg"></div>
<div class="aura-noise"></div>

<header class="topbar">
    <div class="topbar-inner">
        <div class="brand-lockup">
            <div class="crown-badge"><i class="fas fa-crown"></i></div>
            <div>
                <div class="brand-name">PRINCE</div>
                <div class="brand-sub">VIP Token Command Console</div>
            </div>
        </div>
        <div class="status-cluster">
            <div class="pill-live"><span class="dot"></span> Smart Mode Always ON</div>
            <div class="pill-scope"><i class="fas fa-bolt"></i> New IDs Only</div>
        </div>
    </div>
</header>

<main class="shell">
    <section class="panel">
        <div class="aura-kicker"><i class="fas fa-gem"></i> VIP Aura Architecture</div>
        <h1 class="aura-headline">60-Day Long-Lived Token Engine.</h1>
        <p class="aura-copy">
            Dedicated session extraction built for multi-strategy fallback, automatic 60-day token exchange,
            and clean cookie/app token output — strictly without legacy clutter.
        </p>

        <div class="vip-banner">
            <i class="fas fa-shield-halved"></i>
            <div>
                <strong>Strict New-Account Policy</strong>
                <p>Is dashboard se <strong>only new ID ka token niklega</strong>. Purani ya older IDs checkpoint/login block ke kaaran fail ho sakti hain, isliye fresh account hi use karein.</p>
            </div>
        </div>

        <div class="metrics-row">
            <div class="metric-tile">
                <div class="metric-val">60D</div>
                <div class="metric-lbl">Auto Long-Lived Validity</div>
            </div>
            <div class="metric-tile">
                <div class="metric-val">4x</div>
                <div class="metric-lbl">Smart Fallback Chains</div>
            </div>
            <div class="metric-tile">
                <div class="metric-val">6</div>
                <div class="metric-lbl">Target App Sessions</div>
            </div>
        </div>

        <div class="spec-grid">
            <div class="spec-card">
                <i class="fas fa-lock"></i>
                <h3>AES-GCM Payload</h3>
                <p>Password encryption before dispatch with ephemeral device telemetry.</p>
            </div>
            <div class="spec-card">
                <i class="fas fa-infinity"></i>
                <h3>Auto Exchange</h3>
                <p>Short-lived tokens automatically upgrade to 60-day long-lived tokens.</p>
            </div>
            <div class="spec-card">
                <i class="fas fa-layer-group"></i>
                <h3>Smart Retry</h3>
                <p>Cycles FB4A, Messenger, FB Lite, and retry passes automatically.</p>
            </div>
            <div class="spec-card">
                <i class="fas fa-cubes"></i>
                <h3>App Matrix</h3>
                <p>Converts sessions across Android, Messenger, Lite, Ads &amp; Pages.</p>
            </div>
        </div>
    </section>

    <section class="panel">
        <div class="console-head">
            <h2>Extractor</h2>
            <span class="locked-badge"><i class="fas fa-infinity"></i> 60D Auto</span>
        </div>

        <div class="smart-locked-bar">
            <div class="smart-locked-left">
                <i class="fas fa-circle-check"></i>
                <div>
                    <strong>Smart Mode (auto long-lived token)</strong>
                    <span>Always active — 60-day token extraction enforced</span>
                </div>
            </div>
            <span class="always-chip">ALWAYS ON</span>
        </div>

        <div class="alert" id="alert"></div>

        <form id="loginForm">
            <input type="hidden" id="smartMode" value="true">

            <div class="field">
                <input type="text" id="email" placeholder=" " required>
                <label>New ID Email / Phone</label>
                <i class="fas fa-user-astronaut icon-right"></i>
            </div>

            <div class="field">
                <input type="password" id="password" placeholder=" " required>
                <label>Password</label>
                <i class="fas fa-key icon-right"></i>
                <span class="toggle-pass" onclick="togglePassword()">
                    <i class="fas fa-eye"></i>
                </span>
            </div>

            <button type="submit" class="submit-btn" id="loginBtn">
                <span id="btnText">Launch Extraction</span>
                <span id="btnLoading" class="spinner" style="display:none;"></span>
            </button>
        </form>

        <div class="results-section" id="results">
            <h3 style="color: var(--gold-bright); margin-bottom:14px; font-size:0.98rem;">
                <i class="fas fa-check-circle"></i> Session Extracted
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
                    <span><i class="fas fa-cookie-bite"></i> Cookies</span>
                    <button class="copy-btn" onclick="copyToken('cookiesText')">Copy</button>
                </div>
                <div id="cookiesText"></div>
            </div>
            <div id="convertedTokens"></div>
            <div id="attemptsLog"></div>
        </div>
    </section>
</main>

<!-- 2FA Modal -->
<div class="twofa-modal" id="twofaModal">
    <div class="twofa-content">
        <h2 style="color: var(--amber); margin-bottom:12px; text-align:center;">
            <i class="fas fa-shield-alt"></i> 2FA Verification
        </h2>
        <p style="margin-bottom:22px; color: var(--muted); text-align:center; font-size:0.88rem;">
            Facebook ने OTP भेजा है। WhatsApp/Mobile check करें और code डालें।
        </p>
        <div class="field">
            <input type="text" id="otpCode" placeholder=" " maxlength="8">
            <label>Enter OTP Code</label>
            <i class="fas fa-sms icon-right"></i>
        </div>
        <div class="modal-actions">
            <button class="submit-btn" onclick="submitOTP()" style="flex:1;">Verify</button>
            <button class="cancel-btn" onclick="close2FAModal()">Cancel</button>
        </div>
    </div>
</div>

<script>
function showAlert(msg, type) {
    const a = document.getElementById('alert');
    a.textContent = msg;
    a.className = 'alert alert-' + (type || 'error');
    a.style.display = 'block';
    setTimeout(() => a.style.display = 'none', 6000);
}

function togglePassword() {
    const inp = document.getElementById('password');
    const ic = document.querySelector('.toggle-pass i');
    if (inp.type === 'password') { inp.type = 'text'; ic.className = 'fas fa-eye-slash'; }
    else { inp.type = 'password'; ic.className = 'fas fa-eye'; }
}

function copyToken(id) {
    const t = document.getElementById(id).textContent;
    navigator.clipboard.writeText(t).then(() => showAlert('Copied to clipboard.', 'success'));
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
    document.getElementById('btnText').style.display = on ? 'none' : 'inline';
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
            <div style="background: rgba(139,92,246,0.12); padding:12px 15px; border-radius:12px;
                        margin-bottom:12px; font-size:0.82rem; color:#e2e8f0;
                        border:1px solid rgba(139,92,246,0.35);">
                <b style="color:#c4b5fd;">Token Telemetry</b><br>
                App: <b>${i.app_id || '-'}</b> &nbsp;|&nbsp;
                Valid: <b>${i.is_valid ? 'Yes' : 'No'}</b> &nbsp;|&nbsp;
                Expires: <b>${exp}</b>
            </div>`;
    } else { infoWrap.innerHTML = ''; }

    const llWrap = document.getElementById('longLivedBox');
    if (data.long_lived_token) {
        llWrap.innerHTML = `
            <div class="token-box" style="border-color:rgba(253,224,71,0.55); background: rgba(234,179,8,0.08);">
                <div class="token-title">
                    <span><i class="fas fa-infinity"></i> Long-Lived Token (60 days)</span>
                    <button class="copy-btn" onclick="copyToken('llText')">Copy</button>
                </div>
                <div id="llText">${data.long_lived_token.access_token}</div>
                <div style="font-size:0.74rem; color:#fde047; margin-top:8px;">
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
        let html = '<h4 style="color:var(--gold-bright); margin:15px 0 8px; font-size:0.88rem;">' +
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
        let html = '<div style="margin-top:14px; font-size:0.75rem; color:var(--muted);">' +
                   '<b style="color:#e2e8f0;">Smart Mode Log:</b><br>';
        data.attempts.forEach(a => {
            const tag = a.status === 'success' ? '[OK]' : (a.status === '2fa' ? '[2FA]' : '[FAIL]');
            html += `${tag} ${a.method} (${a.client}) -> ${a.status}<br>`;
        });
        html += `</div>`;
        log.innerHTML = html;
    } else { log.innerHTML = ''; }

    document.getElementById('results').style.display = 'block';
    showAlert('60-day long-lived token flow completed.', 'success');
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
            smart: true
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
        smart = True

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
    print("  PRINCE VIP — Smart Token Extractor (Always ON)")
    print("=" * 60)
    port = int(os.environ.get("PORT", 5000))
    host = os.environ.get("HOST", "0.0.0.0")
    print(f"\nServer: http://{host}:{port}")
    print("Press Ctrl+C to stop\n")
    app.run(debug=False, host=host, port=port)
