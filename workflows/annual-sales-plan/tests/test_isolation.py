import os
import re

import run
from helpers import HERE, copy_data

BUILD = os.path.dirname(HERE)


def sources():
    for folder in ("salesplan",):
        for f in sorted(os.listdir(os.path.join(BUILD, folder))):
            if f.endswith(".py"):
                yield os.path.join(BUILD, folder, f), open(os.path.join(BUILD, folder, f)).read()
    yield os.path.join(BUILD, "run.py"), open(os.path.join(BUILD, "run.py")).read()


def test_sources_never_name_the_planted_pattern_notes():
    for path, text in sources():
        assert "PLANTED_PATTERNS" not in text.upper(), path
        assert "answer/" not in text.lower() and "answer\"" not in text.lower(), path


def test_pipeline_reads_only_the_five_shared_files():
    from salesplan import dataio
    assert sorted(dataio.REQUIRED) == ["accounts.csv", "customers.csv", "deals.csv", "reps.csv", "segments.csv"]
    for path, text in sources():
        for m in re.findall(r"open\(([^)]*)\)", text):
            assert "data" not in m or "data_dir" in m or "path" in m, (path, m)


def test_run_does_not_need_the_notes_file(tmp_path, cfg):
    # the temp copy holds only the five CSVs, so no notes file is reachable from it
    p = copy_data(tmp_path / "d")
    assert sorted(os.listdir(p)) == ["accounts.csv", "customers.csv", "deals.csv", "reps.csv", "segments.csv"]
    _, a = run.build_texts(cfg, p)
    _, b = run.build_texts(cfg)
    assert a == b


def test_build_folder_has_no_datetime_now():
    for path, text in sources():
        assert "datetime.now" not in text and "date.today" not in text and "time.time" not in text, path
