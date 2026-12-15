from mailbox_monitor.evaluate import evaluate
from mailbox_monitor.detector import ReferenceDetector
from test_detector import image,config
import pytest

def test_offline_evaluation(tmp_path):
    empty=image()
    one=image([(20,40,65,80)])
    two=image([(20,40,65,80),(90,45,145,85)])
    for name,content in [("empty.jpg",empty),("one.jpg",one),("two.jpg",two)]:
        (tmp_path/name).write_bytes(content)
    manifest=tmp_path/"labels.csv"
    manifest.write_text("sequence,image,occupancy,addition\na,empty.jpg,EMPTY,0\na,one.jpg,OCCUPIED,0\na,two.jpg,OCCUPIED,1\n")
    result=evaluate(ReferenceDetector(empty,config()),tmp_path,manifest)
    assert result["frames"]==3 and result["OCCUPIED->OCCUPIED"]==2
    assert result["addition_expected_1_predicted_1"]==1
    manifest.write_text("sequence,image,occupancy,addition\na,../private.jpg,EMPTY,0\n")
    with pytest.raises(ValueError,match="escapes"):
        evaluate(ReferenceDetector(empty,config()),tmp_path,manifest)
