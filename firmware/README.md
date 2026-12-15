# Timer Camera F ファームウェア導入手順

[初回導入ガイド](../docs/getting-started.md)

> [最新CI](https://github.com/bleach31/mailbox-monitor/actions)でファームウェアビルドの合格を確認してから実機に書き込む。

## 1. Windowsで準備する

GitとPython 3を準備し、PowerShellで実行する。VS CodeのPlatformIO拡張を使ってもよい。

```powershell
git clone https://github.com/bleach31/mailbox-monitor.git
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

撮影枠以外に電源を入れても画像がすぐに届くわけではない。次の定刻を待ち、Web UIで写真と撮影時刻を確認する。実機の電源動作は未検証。

