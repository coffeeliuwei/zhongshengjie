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
