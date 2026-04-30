-- 007_add_outreach_log.sql
-- Phase 6.1: tracks every action-required notification sent to account managers.

CREATE TABLE IF NOT EXISTS outreach_log (
    id                   uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    customer_id          uuid        REFERENCES customers(id) ON DELETE SET NULL,
    account_manager_email text       NOT NULL,
    channel              text        NOT NULL CHECK (channel IN ('email', 'slack')),
    sent_at              timestamptz NOT NULL DEFAULT now(),
    brief_snapshot       text,
    message_id           text,
    success              boolean     NOT NULL DEFAULT true
);

CREATE INDEX IF NOT EXISTS outreach_log_customer_id_idx ON outreach_log(customer_id);
CREATE INDEX IF NOT EXISTS outreach_log_sent_at_idx     ON outreach_log(sent_at DESC);
