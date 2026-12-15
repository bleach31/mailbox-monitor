# Timer Camera Fの書き込み（VS Code + PlatformIO）

## 1. プロジェクトを開く

1. VS Codeの拡張機能で **PlatformIO IDE** をインストールする。
2. [リポジトリ](https://github.com/bleach31/mailbox-monitor) をclone（またはZIPで取得）する。
3. VS Codeの「ファイル → フォルダーを開く」で **firmware** フォルダー（platformio.iniがある場所）を開く。

ボードやライブラリの設定は済んでいる。新規プロジェクトの作成は不要。

## 2. 接続情報を入力する

VS Codeのエクスプローラーで `include/local_config.example.h` をコピーし、同じフォルダーに `local_config.h` として保存する。

| 設定 | 入力内容 |
|---|---|
| WIFI_SSID | 2.4GHz Wi-Fiの名前 |
| WIFI_PASSWORD | Wi-Fiのパスワード |
| CAPTURE_URL | サーバーのセットアップ完了時に表示されたカメラ送信先 |
| DEVICE_TOKEN | サーバーで生成されたデバイストークン |
| ROOT_CA | サーバーの証明書を発行したCAのルート証明書（PEM） |

デバイストークンはLinuxサーバーで確認できる。

```bash
grep '^DEVICE_TOKEN=' ~/mailbox-monitor/deploy/.env
```

トークンの値だけをコピーする（外側の引用符は含めない）。

ROOT_CAは証明書発行元の公式サイトから取得する。Let's Encryptの場合は[公式証明書一覧](https://letsencrypt.org/certificates/)から実際の証明書チェーンに対応するルート証明書を選ぶ。

```cpp
constexpr char ROOT_CA[] = R"PEM(
-----BEGIN CERTIFICATE-----
ここにルート証明書の本文
-----END CERTIFICATE-----
)PEM";
```

local_config.hはGitに登録しない。HTTPSの証明書検証は無効にしない。

## 3. ビルド・書き込み

1. Timer Camera FをUSBデータケーブルでPCに接続する。
2. VS Code下部の **✓ Build** を押す。
3. SUCCESSが表示されたら **→ Upload** を押す。

書き込み先が自動認識されない場合は、PlatformIOのDevicesでCOMポートを確認し、platformio.iniに `upload_port = COM5` など実際のポートを指定する。

## 4. 写真を確認する

バッテリー動作時はPWRボタンを約2秒長押しして起動し、離す。USB接続中は書き込み直後または本体RESETで起動する。RTCの定時・復旧起動ではない通常起動は即時撮影し、Web画面の「手動撮影（テスト）」に最新1枚を表示する。ページを更新して確認する。定時撮影・監視・通知とは独立している。

定時撮影は日本時間8・10・12・14・16・18・20・21時、受信猶予5分。手動撮影を含む実機の電源・起動判定は未検証。

## 暗所撮影

OV3660の自動露光・ゲイン上限を暗所向けに調整し、撮影前に約2.5秒の露光安定待ちを行う（通信時間を優先するため短縮する場合あり）。VGAと30秒の動作上限は維持。Web画面では暗部補正表示と補正前の画像を比較できる。撮影条件を変更した後は自動認識を再校正する。完全な暗闇では照明が必要。実機の改善幅は未確認。

## 1分周期テスト

PlatformIOのプロジェクトタスクで **timer_camera_f_test → General → Upload** を選ぶ。起動直後と毎分のRTC起動で撮影・送信し、Web画面の「手動撮影（テスト）」を更新する。最新1枚のみ保持し、定時撮影や通知には反映しない。各サイクルの最大動作時間は30秒。通信失敗時も次の分で再試行する。初回は分境界をまたぐことがある。

テスト中は電池消費が大幅に増えるため、短時間だけ使用する。監視開始済みの場合、テスト画像は定時枠を満たさないので未着通知が発生し得る。試験終了後は **timer_camera_f → General → Upload** で通常運用に戻す。local_config.hやサーバーの変更は不要。実機の1分周期は未検証。
