"""Require complete request hashes and same-campaign evidence references."""

from alembic import op

revision = '0003_reporting_integrity'
down_revision = '0002_reporting'
branch_labels = None
depends_on = None


def upgrade():
    op.execute('''ALTER TABLE wardwatch.campaigns DROP CONSTRAINT campaign_request_pair;
        ALTER TABLE wardwatch.campaigns ADD CONSTRAINT campaign_request_pair CHECK
        ((create_key IS NULL AND request_hash IS NULL) OR
        (create_key IS NOT NULL AND request_hash IS NOT NULL AND request_hash ~ '^[a-f0-9]{64}$'));
        ALTER TABLE wardwatch.photos ADD CONSTRAINT photo_campaign_reference UNIQUE(id,campaign_id);
        ALTER TABLE wardwatch.verification_votes ADD CONSTRAINT vote_evidence_campaign
        FOREIGN KEY(evidence_photo_id,campaign_id) REFERENCES wardwatch.photos(id,campaign_id);
        ALTER TABLE wardwatch.analysis_jobs ADD CONSTRAINT analysis_campaign_reference UNIQUE(id,campaign_id);
        ALTER TABLE wardwatch.review_decisions ADD CONSTRAINT decision_analysis_campaign
        FOREIGN KEY(analysis_job_id,campaign_id) REFERENCES wardwatch.analysis_jobs(id,campaign_id);''')


def downgrade():
    raise RuntimeError('Destructive downgrade is disabled; apply a reviewed forward migration')
