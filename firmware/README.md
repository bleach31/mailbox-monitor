# ファームウェア（実験段階）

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
