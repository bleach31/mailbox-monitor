# Timer Camera F用ホルダー

[CI](https://github.com/bleach31/mailbox-monitor/actions) の hardware-cad から timercam-f-wall-holder-rev-c をダウンロードし、STLを展開する。

Bambu Studioで背面テープ貼付面を下にして印刷。PETG、積層0.2 mm、壁4周、インフィル20〜30%を目安にする。

本体が無理なく着脱できるか確認し、仮置きで画角・Wi-Fiを確認してから両面テープで壁面に固定する。テープは背板だけに貼る。上側30 mm、ラッチ側6 mm以上の空間を確保する。

取り外しはラッチを外側へ押し、本体を上にスライドする。

STLを自分で生成する場合：

```bash
openscad -o timercam_f_wall_holder.stl hardware/timercam_f_wall_holder.scad
```

Rev Bは左右・前後のクリアランスを0.20 mm、上端の隙間を0.25 mmに縮小。Rev Aの実機試着で全体の緩さが報告されたため修正した。Rev Bの実物の嵌合・保持力は未確認。無理に挿入せず、確認前は頭上に取り付けない。

## Rev C: φ5 mm砲弾型LED対応

ラッチと反対側に前方照射用のLEDホルダー（穴φ5.1、外径φ9、保持部3 mm、側面開口6.5 mm）を追加。LEDは側面から入れて穴へ向けて押し込み、ツバを保持部の下に当てる。部品寸法・造形誤差により圧入具合は異なるため、仮合わせして必要なら穴を調整する。金属壁への短絡防止のためリード・抵抗・はんだ接合部を絶縁する。既存の本体嵌合・ラッチ寸法は維持。ケース幅は8 mm増加。実機嵌合と照射効果は未確認。外付けLEDはGrove端子のGPIO13（黄線）で撮影時のみ駆動する。配線は[ファームウェアの説明](../firmware/README.md#grove外付けled照明)を参照。
