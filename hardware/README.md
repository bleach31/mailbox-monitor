# Timer Camera F用ホルダー

[CI](https://github.com/bleach31/mailbox-monitor/actions) の hardware-cad から timercam-f-wall-holder-rev-b をダウンロードし、STLを展開する。

Bambu Studioで背面テープ貼付面を下にして印刷。PETG、積層0.2 mm、壁4周、インフィル20〜30%を目安にする。

本体が無理なく着脱できるか確認し、仮置きで画角・Wi-Fiを確認してから両面テープで壁面に固定する。テープは背板だけに貼る。上側30 mm、ラッチ側6 mm以上の空間を確保する。

取り外しはラッチを外側へ押し、本体を上にスライドする。

STLを自分で生成する場合：

```bash
openscad -o timercam_f_wall_holder.stl hardware/timercam_f_wall_holder.scad
```

Rev Bは左右・前後のクリアランスを0.20 mm、上端の隙間を0.25 mmに縮小。Rev Aの実機試着で全体の緩さが報告されたため修正した。Rev Bの実物の嵌合・保持力は未確認。無理に挿入せず、確認前は頭上に取り付けない。
