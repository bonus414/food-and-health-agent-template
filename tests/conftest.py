import os, tempfile, pytest

@pytest.fixture
def db_path(monkeypatch):
    fd, path = tempfile.mkstemp(suffix=".sqlite")
    os.close(fd)
    monkeypatch.setenv("SQLITE_PATH", path)
    # reload config + db so they pick up the temp path
    import importlib
    from core import config, db
    importlib.reload(config); importlib.reload(db)
    db.init_db()
    yield path
    os.unlink(path)
