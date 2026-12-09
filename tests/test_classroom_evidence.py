from contextlib import closing

import pytest

from tools.classroom_evidence import connect, issue, receive, verify


@pytest.mark.parametrize("strict", [True, False])
def test_classroom_provenance(tmp_path, strict):
    with closing(connect(tmp_path / "teacher.sqlite")) as db:
        run, writer, student = issue(db, "S01", "fixture" if strict else None)
        def generate(model, workflow, stage, history, context):
            assert model == "fixture" and "阶段" in workflow
            if stage == "final":
                assert history["decision"] == "choice"
            return ("teacher " + stage).encode()
        def send(stage, token, text):
            return receive(db, run, stage, token, text.encode(), generate)
        with pytest.raises(ValueError):
            send("final", writer, "early")
        send("brief", writer, "brief")
        send("draft", writer, "draft")
        with pytest.raises(PermissionError):
            send("decision", writer, "pretend")
        send("decision", student, "choice")
        output = send("final", writer, "context")
        assert send("final", writer, "context") == output
        with pytest.raises(ValueError):
            send("final", writer, "replacement")
        submitted = tmp_path / "chapter.md"
        submitted.write_bytes(output if strict else b"context")
        assert verify(db, run, submitted)["生成来源核验通过"] is strict
        assert verify(db, run, submitted)["核验通过"]
        submitted.write_bytes(b"altered")
        assert not verify(db, run, submitted)["核验通过"]


def test_breaker_recovery_and_stale_completion():
    from tools.classroom_evidence import CircuitOpen, ModelCircuit
    now = [0]
    circuit = ModelCircuit(threshold=1, cooldown=3, clock=lambda: now[0])
    with circuit.attempt():
        with pytest.raises(ConnectionError), circuit.attempt():
            raise ConnectionError()
    with pytest.raises(CircuitOpen) as err, circuit.attempt():
        pytest.fail("冷却期间不应调用模型")
    assert err.value.retry_after == 3
    now[0] = 3
    with pytest.raises(TimeoutError), circuit.attempt():
        with pytest.raises(CircuitOpen), circuit.attempt():
            pytest.fail("半开只允许一次探测")
        raise TimeoutError()
    now[0] = 6
    with circuit.attempt():
        pass
    assert circuit.open_until is None and circuit.failures == 0


def test_breaker_preserves_run(tmp_path):
    from tools.classroom_evidence import CircuitOpen, ModelCircuit
    now = [0]
    circuit = ModelCircuit(clock=lambda: now[0])
    with closing(connect(tmp_path / "class.sqlite")) as db:
        run, writer, _ = issue(db, "01", "fixture")
        receive(db, run, "brief", writer, b"brief")
        def unavailable(*args):
            raise TimeoutError()
        def submit(fn):
            return receive(db, run, "draft", writer, b"material", fn, lambda model: circuit)
        for _ in range(3):
            with pytest.raises(TimeoutError):
                submit(unavailable)
        with pytest.raises(CircuitOpen):
            submit(unavailable)
        assert db.execute("SELECT stage FROM events").fetchall() == [("brief",)]
        now[0] = 30
        assert submit(lambda *args: b"recovered") == b"recovered"
        assert submit(unavailable) == b"recovered"
