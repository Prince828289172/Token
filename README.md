# 🧠 Token tols rk raja

Facebook Token Extractor — Android WebView App

## 🚀 Setup

### 1. Flask App Host करें
- अपने `smart_token_extractor.py` को [Render.com](https://render.com) पर deploy करें
- URL मिलेगा जैसे: `https://rkraja-token.onrender.com`

### 2. URL अपडेट करें
`app/build.gradle` में:
```gradle
buildConfigField "String", "APP_URL", "\"https://rkraja-token.onrender.com\""
```

### 3. APK Build करें (AndroidIDE)
```bash
./gradlew assembleDebug
```

APK मिलेगा: `app/build/outputs/apk/debug/app-debug.apk`

## ✨ Features
- 🎨 Live animated background
- 🔥 Smart Mode (auto long-lived token)
- 🔐 2FA support
- 📱 All-app token conversion
- 📋 Copy-to-clipboard

## ⚠️ Disclaimer
सिर्फ अपने खातों के लिए use करें। Educational purpose only.

## 🛠️ Requirements
- AndroidIDE (या Android Studio)
- AGP 7.4.2+
- Min SDK 21 (Android 5.0)
