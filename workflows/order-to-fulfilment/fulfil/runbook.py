"""RUNBOOK.md is built from this registry. Every entry names the test that exercises the failure. A doc test checks that each named test exists."""

ENTRIES = [
    # (feed or output, failure, how the build notices, what it does, what a person checks first, test)
    ("Shop events", "The event file is missing or unreadable", "The file read fails before any order is touched", "Stops with a plain message and exit code 2", "That `inputs/order_events.jsonl` exists and is the file the shop wrote", "test_inputs.py::test_missing_event_file_is_a_clear_message"),
    ("Shop events", "A line is not valid JSON, lacks a field or has an unknown type", "Parsing the line fails", "The line goes to `out/quarantine.csv` with the reason. The rest of the feed carries on", "The quarantine file, then the shop's webhook log for that event", "test_intake.py::test_malformed_lines_are_quarantined"),
    ("Shop events", "The same event arrives twice", "The event id is already stored", "The second copy is counted and has no effect", "Nothing. The count of repeats is in `reports/FLOW.md`", "test_intake.py::test_duplicate_event_id_has_one_effect"),
    ("Shop events", "A payment, edit or cancel arrives before the order is created", "No order row exists for the event", "The event is held and applied in order when the create arrives", "Nothing, unless an `ORPHAN_EVENT` row opens after 72 hours", "test_intake.py::test_payment_before_create_is_held_then_applied"),
    ("Shop events", "The create event never arrives", "A held event is older than 72 hours", "Opens an `ORPHAN_EVENT` exception for support", "The shop for a lost create event", "test_intake.py::test_orphan_event_opens_an_exception"),
    ("Shop events", "An edit arrives with an older revision than the order has", "Revision compared with the stored one", "The edit is ignored and counted as stale", "Nothing, unless the buyer reports a missing change", "test_intake.py::test_stale_edit_is_ignored"),
    ("Orders", "A payment never arrives", "No capture 48 hours after the order", "Opens `PAYMENT_NOT_CAPTURED` for finance. The order stays in awaiting_payment", "The payment provider for the order", "test_orders.py::test_payment_not_captured_opens_an_exception"),
    ("Orders", "An order has a value the rules cannot read", "The rule check raises or the value is outside its bounds", "That order is held with a reason. Other orders are not touched", "The exceptions queue row, which names the value", "test_validate.py::test_one_bad_order_does_not_stop_the_others"),
    ("Vendor submission", "The vendor is unreachable", "The submit call fails", "Retries at 30, 60, 120, 240 and 480 minutes, then the holding list, then a redrive at each cut-off", "`out/holding_list.csv` and the monitor alert for queue age", "test_vendor_submit.py::test_unreachable_vendor_retries_then_holding_list"),
    ("Vendor submission", "The vendor rejects the file and names bad lines", "The response names keys", "Only the named lines go to the holding list with an exception. The rest are sent again at once", "The exception row, which says what to fix", "test_vendor_submit.py::test_named_rejection_holds_only_the_named_lines"),
    ("Vendor submission", "The vendor accepts but the answer is lost", "The call times out", "The next attempt looks the keys up before sending. One job per key", "Nothing. The reconciliation shows no duplicate", "test_crash.py::test_lost_response_gives_one_job_per_key"),
    ("Vendor submission", "The pipeline stops between two steps of a submit", "Lines are marked attempting in SQLite", "On restart each attempting key is looked up before any send", "That the process restarted. No clean-up is needed", "test_crash.py::test_kill_and_restart_at_every_step"),
    ("Vendor updates", "The vendor returns a status update twice", "The update id is already stored", "The repeat is ignored", "Nothing", "test_tracking.py::test_repeated_update_has_no_second_effect"),
    ("Vendor updates", "The vendor gives one tracking number to two orders", "The number is already stored for another order", "Opens `TRACKING_CONFLICT`. The second customer message is sent without the number", "The vendor, for the right number", "test_tracking.py::test_same_tracking_number_on_two_orders_opens_an_exception"),
    ("Customer messages", "The same event runs twice", "Notifications are keyed by order, kind and detail", "One row per key in `out/notifications.csv`", "Nothing", "test_tracking.py::test_notification_written_once"),
    ("Reconciliation", "The vendor cannot be read", "The vendor list call fails", "Vendor checks are skipped and the day is recorded as unreadable. Shop and pipeline checks still run", "The monitor alerts, which do not need the vendor", "test_recon.py::test_vendor_unreadable_skips_vendor_checks"),
    ("Reconciliation", "The vendor ships more than ordered, or ships with no order", "Vendor job list compared with the pipeline lines", "A finding in `out/reconciliation.csv`", "The vendor job list for the key", "test_recon.py::test_vendor_side_findings"),
    ("Monitor", "The vendor is down for hours", "Error rate and queue age cross their limits", "Alerts open in `out/alerts.csv` and clear when the vendor is back", "The vendor status page, then the holding list", "test_monitor.py::test_alerts_open_and_clear"),
]


def markdown():
    L = ["# Runbook", "",
         "Built by `run.py` from the failures that the tests exercise. Each row names its test, and a doc test checks that the test exists.", "",
         "| Feed or output | What goes wrong | How the build notices | What it does | What a person checks first | Test |", "|---|---|---|---|---|---|"]
    for e in ENTRIES:
        L.append("| " + " | ".join(x.replace("|", "/") for x in e[:5]) + f" | `{e[5]}` |")
    L += ["", "## Reading the exceptions queue", "",
          "- `out/exceptions.csv` has one row per problem. Filter on `owner_role` and `status` = open.",
          "- `what_was_found` names the line, the value and the order contents. `suggested_fix` says what to ask for or decide.",
          "- A row with `blocks_order` = yes keeps the order out of the vendor file until the data passes or a person cancels.", ""]
    return "\n".join(L)
