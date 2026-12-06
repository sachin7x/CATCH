from v_app.storage import SQLiteSessionStore


def test_messages_are_persisted_and_scoped_by_tenant(tmp_path):
    database = tmp_path / "sessions.sqlite3"
    store = SQLiteSessionStore(database)
    store.append_message("tenant-a", "session-1", "user", "hello")
    store.append_message("tenant-a", "session-1", "assistant", "world", {"status": "unknown"})

    reopened = SQLiteSessionStore(database)
    assert [m["content"] for m in reopened.list_messages("tenant-a", "session-1")] == [
        "hello",
        "world",
    ]
    assert reopened.list_messages("tenant-b", "session-1") == []


def test_session_listing_returns_only_requested_tenant(tmp_path):
    store = SQLiteSessionStore(tmp_path / "sessions.sqlite3")
    store.append_message("tenant-a", "a-session", "user", "a")
    store.append_message("tenant-b", "b-session", "user", "b")

    assert [item["session_id"] for item in store.list_sessions("tenant-a")] == ["a-session"]
    assert [item["session_id"] for item in store.list_sessions("tenant-b")] == ["b-session"]


def test_database_file_permissions_are_private_on_posix(tmp_path):
    import os
    import stat

    if os.name != "posix":
        return
    database = tmp_path / "private.sqlite3"
    SQLiteSessionStore(database)
    assert stat.S_IMODE(database.stat().st_mode) == 0o600
