import sqlite3
from pathlib import Path
import importlib.util
import pytest
spec=importlib.util.spec_from_file_location("backup",Path(__file__).resolve().parents[2]/"deploy/backup.py")
module=importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

def test_online_backup(tmp_path):
    source=tmp_path/"source.db"
    target=tmp_path/"backup.db"
    with sqlite3.connect(source) as db:
        db.execute("CREATE TABLE sample(n INTEGER)")
        db.execute("INSERT INTO sample VALUES(123)")
    module.backup(source,target)
    with sqlite3.connect(target) as db:
        assert db.execute("SELECT n FROM sample").fetchone()==(123,)
    assert target.stat().st_mode & 0o777 == 0o600
    with pytest.raises(FileExistsError):
        module.backup(source,target)
    with pytest.raises(ValueError):
        module.backup(source,source)
