# 自動認識の校正（任意）

## WebUIで基準画像を登録（推奨）

1. 郵便受けを空にし、定時撮影を待つ。
2. 最新画像または撮影履歴から空の写真を確認する。
3. 確認欄にチェックし「この画像を空の基準画像に設定」を押す。
4. 差分率を空・投函・回収時に確認する。再登録・解除もWebUIから可能。

基準画像は補正前JPEGのコピーをSQLiteに保持し、30日間の削除対象から除外する。
差分率はRチャンネルを160×120に縮小し、中央値による限定的な露出正規化後に画素差15以上の割合を算出する。暗すぎる画像、低コントラスト、サイズ不一致は計測不能。表示用補正と独立している。
この段階は観測専用であり、差分率は確率ではない。投函判定・投函通知は未校正のまま。電池・通信監視は従来通り。

## 従来のファイルベース校正（上級者向け）

既存の校正済み環境はそのまま利用できる。従来の判定器が有効なときはWebUIによる基準画像変更を禁止する。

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
