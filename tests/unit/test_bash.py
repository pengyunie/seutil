import os
import socket
import subprocess
from pathlib import Path

import pytest

import seutil as su


def test_run():
    assert su.bash.run("echo 'hello world'").stdout == "hello world\n"


def test_check_returncode():
    with pytest.raises(su.bash.BashError):
        su.bash.run("echo 'hello world' && exit 1", check_returncode=0)

    with pytest.raises(su.bash.BashError):
        su.bash.run("echo 'hello world'", check_returncode=1)


def test_inherit_env():
    os.environ["TEST_SEUTIL_BASH_ENV"] = "1"
    assert su.bash.run("echo $TEST_SEUTIL_BASH_ENV").stdout == "1\n"


def test_update_env():
    os.environ["TEST_SEUTIL_BASH_ENV"] = "1"
    su.bash.run("export TEST_SEUTIL_BASH_ENV=2", update_env=True)
    assert os.environ["TEST_SEUTIL_BASH_ENV"] == "2"

    os.environ["TEST_SEUTIL_BASH_ENV"] = "1"
    su.bash.run(
        "unset TEST_SEUTIL_BASH_ENV",
        update_env=True,
        update_env_clear_existing=True,
    )
    assert "TEST_SEUTIL_BASH_ENV" not in os.environ


@pytest.mark.parametrize("redirect", ["", " > a.txt", " 2>&1"])
def test_issue67_kills_child_on_timeout(tmp_path: Path, monkeypatch, redirect):
    # The child signals readiness before the timeout starts. Its socket stays
    # open until it exits, independently of stdout and stderr redirection.
    parent, child = socket.socketpair()
    with parent, child:
        parent.settimeout(5)
        fd = child.fileno()
        communicate = subprocess.Popen.communicate

        def wait_for_child(process, **kwargs):
            child.close()
            assert parent.recv(1) == b"R"
            return communicate(process, **kwargs)

        monkeypatch.setattr(subprocess.Popen, "communicate", wait_for_child)
        # A trailing command prevents the outer shell from exec'ing the child.
        cmd = f"bash -c 'printf R >&{fd}; read -r -t 30 <&{fd}'{redirect}; :"
        with pytest.raises(su.bash.TimeoutExpired):
            su.bash.run(cmd, cwd=tmp_path, pass_fds=(fd,), timeout=0.1)
        assert parent.recv(1) == b""
