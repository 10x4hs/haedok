# Android 앱(TWA) — 다시 만드는 법과 꼭 지킬 것

첫 화면의 Android 다운로드 버튼은 `app/static/haedok.apk`를 내려 준다. 이 앱은 화면을 따로 만든 앱이 아니라,
웹사이트를 주소창 없이 여는 껍데기(Trusted Web Activity)다. Bubblewrap으로 만든 프로젝트는 저장소 밖
`~/haedok-twa`에 있다.

| 항목 | 값 |
|---|---|
| 패키지 이름 | `app.vercel.saipr_reading.twa` (바꾸면 다른 앱이 된다 — 기존 설치 위에 업데이트되지 않는다) |
| 여는 주소 | `https://haedok.vercel.app/?source=twa` |
| 지금 버전 | 1.0.1 (버전 코드 2), 2026-12-04 |
| 서명 지문(SHA-256) | `7F:D4:97:F9:…:06:48` — `ANDROID_CERT_SHA256` 환경 변수와 `/.well-known/assetlinks.json`에 같은 값 |

## 버전 기록

- **1.0.1 (2026-12-04)** — 여는 주소를 `saipr-reading.vercel.app`에서 `haedok.vercel.app`으로 바꿨다.
  1.0.0은 서비스 주소가 바뀐 뒤에도 예전 주소를 열어서, 웹과 로그인 상태가 따로였고 현재 주소의 링크를 열면
  주소창이 나타났다.
- **1.0.0 (2026-11-06)** — 처음 만든 판.

## 꼭 지킬 것

1. **서명 키를 잃지 않는다.** 키와 비밀번호는 저장소에 넣지 않는다(`~/haedok-keystore/`). 같은 키로 서명한
   APK만 기존 앱 위에 설치된다. 노트북 밖에 한 부 더 보관한다.
2. **예전 주소(`saipr-reading.vercel.app`)를 지우지 않는다.** 1.0.0을 설치한 사람의 앱은 그 주소를 연다.
   직접 배포한 APK는 자동으로 업데이트되지 않으므로, 그 주소가 사라지면 그 앱은 열리지 않는다.
3. **`assetlinks.json`을 깨뜨리지 않는다.** 두 주소 모두 위 지문을 실어야 앱이 전체 화면으로 열린다.
   `ANDROID_PACKAGE` · `ANDROID_CERT_SHA256`을 바꾸면 앱 위에 주소창이 나타난다.

## 다시 만들기

`~/haedok-twa`의 `twa-manifest.json` · `app/build.gradle`에서 버전(`versionCode`는 반드시 올린다)을 고친 뒤:

```sh
cd ~/haedok-twa
export JAVA_HOME=/opt/homebrew/opt/openjdk@17/libexec/openjdk.jdk/Contents/Home ANDROID_HOME=~/Library/Android/sdk
./gradlew assembleRelease
BT=$ANDROID_HOME/build-tools/36.0.0
$BT/zipalign -f -p 4 app/build/outputs/apk/release/app-release-unsigned.apk a.apk
KS="$(cat ~/haedok-keystore/PASSWORD.txt)" $BT/apksigner sign --ks ~/haedok-keystore/haedok.keystore \
  --ks-key-alias haedok --ks-pass env:KS --key-pass env:KS --out haedok.apk a.apk
$BT/apksigner verify --print-certs haedok.apk     # 지문이 위 표와 같은지 본다
cp haedok.apk <저장소>/app/static/haedok.apk
```

`tests/test_pwa.py`가 실린 APK가 현재 주소를 여는지 확인한다.

## 알려진 한계

- 직접 배포라 자동 업데이트가 없다. 이미 설치한 사람은 새 APK를 직접 받아 설치해야 한다.
- 설치할 때 '출처를 알 수 없는 앱' 허용이 필요하고, 기기에 따라 경고가 나온다.
- 구글의 개발자 인증 정책(2026-09 일부 국가 시행, 2027 확대 예정)이 한국에 적용되면 등록 없이 배포한 APK는
  설치가 어려워진다. 그때는 Google Play 등록이나 PWA 설치 안내로 바꾼다.
