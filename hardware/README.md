# Timer Camera F用ホルダー — Rev N（最終採用版）

2026-12-16に別の設計会話（ちろ）で確定したRev NのOpenSCAD原本 `TimerCamF_N.scad` を、リポジトリの標準設計 `timercam_f_wall_holder.scad` として採用する。旧Rev CはGitの履歴に残る。形状・パラメータは採用時に変更していない。

## STLの入手・印刷

[CI](https://github.com/bleach31/mailbox-monitor/actions) の hardware-cad から `timercam-f-wall-holder-rev-n` をダウンロードし、STLを展開する。

Bambu Studioでは平坦なテープ貼付面を下にして印刷する。材料・造形条件は実物の嵌合とラッチの弾性を確認して決定する。従来のPETG、積層0.2 mm、壁4周、インフィル20〜30%は参考値。

STLを自分で生成する場合：

```bash
openscad -o timercam_f_wall_holder.stl hardware/timercam_f_wall_holder.scad
```

既定の `preview=false`、`test_release=0`、`test_component="dock"` のまま出力する。

## 組み立て・着脱

1. φ5 mm砲弾型LEDと絶縁した配線を背面から取り付ける。必要に応じて配線固定用のスロットを使う。壁面に貼り付ける前に作業する。
2. 平坦な背面に両面テープを貼る。可動ラッチと配線経路は塞がない。
3. Grove端子を下に向け、左のラッチを無理のない範囲で左へ逃がしてカメラを上から挿入する。
4. 取り外し時は左ラッチを解除し、本体を上にスライドする。

Rev Nは左側の上部入口ガイドを削除し、LED側のガイドを残した形状。LEDの発光部露出、背面配線、上からの本体着脱を反映した最終採用版である。外付けLEDの接続は[回路図・配線表](grove-led.md)を参照。

## 確認状況

Rev Nの設計採用は確定。印刷した実物の嵌合・保持力、配線余裕、照射効果の受入結果は別途記録する。無理な圧入やラッチの過大変形を避ける。
