import pytest

from fulfil import sim
from fulfil.config import load_config
from fulfil.inputs import InputError, load, read_lines


def test_missing_event_file_is_a_clear_message(tmp_path):
    with pytest.raises(InputError) as e:
        read_lines(tmp_path / "order_events.jsonl")
    assert "not found" in str(e.value)


def test_missing_resolutions_file_is_a_clear_message(tmp_path):
    (tmp_path / "stock_levels.csv").write_text("sku,from_date,on_hand\n")
    with pytest.raises(InputError):
        load(load_config(), tmp_path)


def test_bad_resolution_line_is_a_clear_message(tmp_path):
    (tmp_path / "resolutions.jsonl").write_text("{not json\n")
    with pytest.raises(InputError) as e:
        load(load_config(), tmp_path)
    assert "line 1" in str(e.value)


def test_bad_stock_row_is_a_clear_message(tmp_path):
    (tmp_path / "resolutions.jsonl").write_text("")
    (tmp_path / "stock_levels.csv").write_text("sku,from_date,on_hand\nTERM-W1,2026-01-01,many\n")
    with pytest.raises(InputError):
        load(load_config(), tmp_path)


def test_empty_event_file_is_a_valid_run_with_no_orders(tmp_path):
    from helpers import make
    pipe, store, _ = make(tmp_path)
    (tmp_path / "order_events.jsonl").write_text("")
    from datetime import datetime
    sim.run(pipe.cfg, tmp_path, pipe.out, pipe=pipe, start=datetime(2026, 9, 1), until=datetime(2026, 9, 2))
    assert store.one("SELECT COUNT(*) n FROM orders")["n"] == 0
    assert store.one("SELECT COUNT(*) n FROM quarantine")["n"] == 0


def test_run_stops_with_exit_code_two_on_a_missing_file(monkeypatch, capsys):
    import run

    def boom(*a, **k):
        raise InputError("input file not found: inputs/order_events.jsonl")
    monkeypatch.setattr(run, "main", boom)
    assert run.cli() == 2
    assert "Stopped: input file not found" in capsys.readouterr().err
