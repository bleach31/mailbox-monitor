# 自動認識の校正（任意）

未校正なら写真を目視する。カメラを固定してから実施する。

1. 空の写真を `deploy/calibration/empty.jpg` に保存する。
2. 同じ場所に `calibration.json` を作り、empty_max、occupied_min、addition_min、min_luminance、min_contrast、pixel_delta の閾値を設定する。
3. 空・投函・追加・回収・暗所の実画像で調整し、別の画像で確認する。暗闇や画角変化では判定不能になり得る。

ラベル付き画像で評価する場合は server/ で実行する。

```bash
python -m mailbox_monitor.evaluate /private/calibration /private/dataset /private/labels.csv
```

CSV列は sequence,image,occupancy,addition。時系列順で、画像パスは相対パス、occupancyはEMPTY/OCCUPIED/UNKNOWN、additionは0/1。

結果が妥当なら [2つのComposeファイルを指定して起動](../deploy/README.md#校正済み環境の更新再作成) する。以後も同じ指定で更新する。写真や設定をGitにコミットしない。

基準画像と評価画像にはWebUIの「補正前の画像（元の向き）」を使用する。表示専用のRチャンネル補正・回転・左右反転は認識処理には適用されない。
