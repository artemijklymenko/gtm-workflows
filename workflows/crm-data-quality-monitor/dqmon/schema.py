"""Column lists for every input and output file, in one place."""
ACCOUNT_COLS = ["account_id", "name", "domain", "city", "country", "industry", "phone", "segment_id", "employees",
                "owner_id", "lifecycle", "created_date", "last_activity_date", "do_not_contact"]
CONTACT_COLS = ["contact_id", "account_id", "name", "role_label", "is_decision_maker", "email", "phone", "country",
                "do_not_contact", "created_date", "last_activity_date"]
DEAL_COLS = ["deal_id", "account_id", "owner_id", "stage", "outcome", "amount_eur", "close_date", "next_step",
             "created_date", "last_activity_date"]
USER_COLS = ["rep_id", "name", "role", "manager_id", "active", "deactivated_on"]
ENROL_COLS = ["enrolment_id", "contact_id", "sequence", "owner_id", "status"]
ARRIVAL_COLS = ["date", "op", "object", "id", "payload"]
EDIT_COLS = ["edit_id", "earliest_day", "finding_rule", "finding_record", "target_object", "target_id", "field", "value"]
DECISION_COLS = ["object", "id_a", "id_b", "decision", "lag_days"]

TABLES = {  # object name -> (file, columns, id column, state attribute)
    "account": ("crm_accounts.csv", ACCOUNT_COLS, "account_id", "accounts"),
    "contact": ("crm_contacts.csv", CONTACT_COLS, "contact_id", "contacts"),
    "deal": ("crm_deals.csv", DEAL_COLS, "deal_id", "deals"),
    "user": ("crm_users.csv", USER_COLS, "rep_id", "users"),
    "enrolment": ("sequence_enrolments.csv", ENROL_COLS, "enrolment_id", "enrol"),
}
