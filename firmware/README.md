# Timer Camera F ファームウェア導入手順

[初回導入ガイド](../docs/getting-started.md)

> [最新CI](https://github.com/bleach31/mailbox-monitor/actions)でファームウェアビルドの合格を確認してから実機に書き込む。

## 1. Windowsで準備する

GitとPython 3を準備し、PowerShellで実行する。VS CodeのPlatformIO拡張を使ってもよい。

```powershell
git clone -b feat/initial-poc https://github.com/bleach31/mailbox-monitor.git
cd mailbox-monitor
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install platformio==6.1.18
Copy-Item firmware\include\local_config.example.h firmware\include\local_config.h
notepad firmware\include\local_config.h
```

すでに設定済みのlocal_config.hがある場合はコピーを省略する。

## 2. 接続情報を設定する

| 設定 | 値 |
|---|---|
| WIFI_SSID / WIFI_PASSWORD | 郵便受けで届く2.4GHz Wi-Fi |
| CAPTURE_URL | サーバーのHTTPSオリジン + /mailbox/api/v1/captures |
| DEVICE_TOKEN | A1のdeploy/.envと同じ値 |
| ROOT_CA | サーバー証明書の信頼できるCA証明書（PEM） |

ROOT_CAは実際の証明書発行元の公式CA配布元などで確認した信頼アンカーを使用する。具体的なCAはサーバーのTLS構成で決まる。中間者から取得した証明書を無条件に信頼しない。HTTPS検証を無効にしない。

PEMを記入する形の例（省略部分は本物のCA証明書全体で置換）：

```cpp
constexpr char ROOT_CA[] = R"PEM(
-----BEGIN CERTIFICATE-----
...確認済みCA証明書の内容...
-----END CERTIFICATE-----
)PEM";
```

local_config.hはGit管理外。認証情報をコミットしない。C++文字列中の引用符・バックスラッシュにはエスケープが必要。

## 3. ビルド・書き込み

```powershell
.\.venv\Scripts\platformio.exe run -d firmware
```

SUCCESSを確認してから、USBデータケーブルでTimer Camera Fを接続する。

```powershell
.\.venv\Scripts\platformio.exe device list
.\.venv\Scripts\platformio.exe run -d firmware -t upload
```

自動ポート選択が失敗する場合はdevice listの実ポート（例COM5）を `--upload-port COM5` で指定する。USB認識・書き込み失敗時はデータケーブル、ドライバー、ポート占有を確認する。

## 4. 動作確認

```mermaid
flowchart TD
 A["電源ON / RTC起動"] --> B{"撮影枠内？"}
 B -->|いいえ| F["次回アラーム・休止"]
 B -->|はい| C["Wi-Fi接続・時刻補正"]
 C --> D["暗所向けJPEG撮影"]
 D --> E["HTTPS送信<br/>最大3試行"]
 E --> F
 C -.失敗.-> F
```

上図は有効RTCの通常フロー。無効RTC時は時刻取得・復旧を行う。撮影枠以外に電源を入れても画像がすぐに届くわけではない。次の定刻を待ち、Web UIで写真と撮影時刻を確認する。実機の電源動作は未検証。

<details>
<summary>開発者向け：RTC、電源管理、ツールチェーン</summary>

PlatformIOのボードは m5stack-timer-cam、センサーはOV3660。初期実装はArduino ESP32 2.xで、後述のとおり3.xへ移行した。include/local_config.example.h を include/local_config.h にコピーし、Wi-Fi、HTTPS接続先、デバイストークン、正しいCA証明書をローカルで設定する。認証情報をGitに含めない。未設定のビルドは画像を送信しない。

RTCはUTC、撮影スケジュールはJST。BM8563の絶対時刻アラームで21時から翌8時まで休止する。相対カウントダウンはRTC無効時の復旧用。ESP深い休止タイマーはUSB試験や異常復旧に使用する。撮影・通信のウォッチドッグ30秒、HTTP試行は初回含め最大3回。リダイレクト禁止、TLS証明書検証必須、再送時は同じ画像バッファを使用する。VGA、自動露光・ゲイン、AEC2 Night Mode、ウォームアップ3フレーム破棄。照明なし。

参考：[Timer Camera F](https://docs.m5stack.com/en/unit/TimerCamera-F)、[TimerCam-arduino](https://github.com/m5stack/TimerCam-arduino)（ピン・RTC）、[esp32-camera](https://github.com/espressif/esp32-camera)（センサー）。

## 実機確認事項

電源ラッチ・RTC割り込み、UTC書き込み・読み戻し、USB時の復旧、ウォッチドッグ、電圧低下時の起動ループ防止、NTP同期、有効RTCでのNTP未同期時の送信、暗所露光安定化、電圧校正、TLSチェーン、HTTP異常注入。実機試験前に無人運転しない。

RTCアラームレジスターと割り込み許可を読み戻し検証する。外部RTC設定失敗時は電源ラッチを維持してESP深い休止へ移行する。通常の電源断より消費電力が増える可能性がある。GPIO保持、I2C切断、USB休止、アラーム復旧を実機で確認する。有効RTCでも短時間SNTP完了を待つ。mktimeによる不正日付の正規化は拒否する。

## ツールチェーン

公式PlatformIO Espressif 32 8.0.0、Arduino-ESP32 3.3.12 / ESP-IDF 5.5.5へ移行（[リリース](https://github.com/platformio/platform-espressif32/releases/tag/v8.0.0)）。RTC、カメラ、TLSを含むビルド・実機互換性を再検証する。未検証ビルドを書き込まない。CIは解決されたパッケージを表示する。Python pip-auditはネイティブファームウェア依存関係を対象としない。

## ウォッチドッグ

Wi-Fi切断・RTC設定まで有効とする。期限到達時は書き換え中のRTCに依存せず、ブロッキング処理前に確定した単調時間ベースの復旧計画を使用し、電源ラッチを保持する。通常・強制休止の実行権をアトミックに一元化する。強制休止は待機電流が増え、NTP補正後の古い枠で復帰する可能性がある。次回起動時にRTC・スケジュールを再検証する。無効RTCはSNTP成功後に撮影・書き込みを行う。実際のタイミング、ラッチ、SDKコールバックの相互作用は実機確認対象。

</details>
