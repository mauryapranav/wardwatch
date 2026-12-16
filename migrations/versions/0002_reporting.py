"""Persist create-request identity and prohibit edits to audit history."""

from alembic import op

revision = '0002_reporting'
down_revision = '0001_foundation'
branch_labels = None
depends_on = None


def upgrade():
    op.execute('''ALTER TABLE wardwatch.campaigns ADD COLUMN create_key uuid,
        ADD COLUMN request_hash text,
        ADD CONSTRAINT campaign_request_pair CHECK
        ((create_key IS NULL AND request_hash IS NULL) OR
         (create_key IS NOT NULL AND request_hash ~ '^[a-f0-9]{64}$'));
        CREATE UNIQUE INDEX campaign_create_requests
        ON wardwatch.campaigns(workspace_id,creator_id,create_key) WHERE create_key IS NOT NULL;
        CREATE FUNCTION wardwatch.reject_history_mutation() RETURNS trigger
        LANGUAGE plpgsql SET search_path=pg_catalog AS $$
        BEGIN RAISE EXCEPTION 'History is append-only' USING ERRCODE='55000'; END; $$;
        CREATE TRIGGER immutable_campaign_events BEFORE UPDATE OR DELETE ON wardwatch.campaign_events
        FOR EACH ROW EXECUTE FUNCTION wardwatch.reject_history_mutation();
        CREATE TRIGGER immutable_review_decisions BEFORE UPDATE OR DELETE ON wardwatch.review_decisions
        FOR EACH ROW EXECUTE FUNCTION wardwatch.reject_history_mutation();''')


def downgrade():
    raise RuntimeError('Destructive downgrade is disabled; apply a reviewed forward migration')
