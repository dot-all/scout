from pathlib import Path

from scout.desktop import SingleInstance, free_port, user_data_dir


def test_each_system_gets_its_own_data_folder() -> None:
    home = {"HOME": "/home/ana", "APPDATA": "C:/Users/ana/AppData/Roaming"}

    assert user_data_dir("darwin", home) == Path("/home/ana/Library/Application Support/Scout")
    assert user_data_dir("win32", home) == Path("C:/Users/ana/AppData/Roaming/Scout")
    assert user_data_dir("linux", home) == Path("/home/ana/.local/share/scout")
    assert user_data_dir("linux", {**home, "XDG_DATA_HOME": "/data"}) == Path("/data/scout")


def test_a_second_launch_cannot_take_the_lock() -> None:
    port = free_port()
    first, second = SingleInstance(port), SingleInstance(port)

    assert first.acquire()
    assert not second.acquire()
    first.release()
    assert second.acquire()
    second.release()
