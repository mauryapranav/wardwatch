-- Private business schema. The browser uses Supabase Auth, never these tables.
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE SCHEMA wardwatch;
REVOKE ALL ON SCHEMA wardwatch FROM PUBLIC;
ALTER DEFAULT PRIVILEGES IN SCHEMA wardwatch REVOKE ALL ON TABLES FROM PUBLIC;
ALTER DEFAULT PRIVILEGES IN SCHEMA wardwatch REVOKE ALL ON SEQUENCES FROM PUBLIC;

CREATE TABLE wardwatch.profiles (
    user_id uuid PRIMARY KEY,
    display_name text NOT NULL CHECK (length(display_name) BETWEEN 1 AND 80),
    deletion_state text NOT NULL DEFAULT 'active'
        CHECK (deletion_state IN ('active','requested','deleted')),
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE wardwatch.workspaces (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    name text NOT NULL CHECK (length(name) BETWEEN 1 AND 100),
    is_demo boolean NOT NULL DEFAULT true,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE wardwatch.workspace_roles (
    workspace_id uuid NOT NULL REFERENCES wardwatch.workspaces(id),
    user_id uuid NOT NULL REFERENCES wardwatch.profiles(user_id),
    role text NOT NULL CHECK (role IN ('citizen','reviewer','admin')),
    PRIMARY KEY (workspace_id,user_id)
);
CREATE TABLE wardwatch.campaigns (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    workspace_id uuid NOT NULL REFERENCES wardwatch.workspaces(id),
    creator_id uuid NOT NULL REFERENCES wardwatch.profiles(user_id),
    title text NOT NULL CHECK (length(title) BETWEEN 3 AND 160),
    description text NOT NULL CHECK (length(description) BETWEEN 1 AND 4000),
    issue_type text NOT NULL CHECK (issue_type IN
        ('pothole','garbage','streetlight','water_leak','drainage','other')),
    status text NOT NULL DEFAULT 'open' CHECK (status IN
        ('open','acknowledged','in_progress','repair_submitted','under_review','resolved','reopened')),
    location geography(Point,4326) NOT NULL,
    version integer NOT NULL DEFAULT 1 CHECK (version > 0),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (id,workspace_id),
    CHECK (NOT ST_IsEmpty(location::geometry))
);
CREATE INDEX campaigns_location_gist ON wardwatch.campaigns USING gist(location);
CREATE INDEX campaigns_workspace_created ON wardwatch.campaigns(workspace_id,created_at,id);
CREATE TABLE wardwatch.campaign_members (
    campaign_id uuid NOT NULL REFERENCES wardwatch.campaigns(id),
    user_id uuid NOT NULL REFERENCES wardwatch.profiles(user_id),
    joined_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (campaign_id,user_id)
);
CREATE INDEX campaign_members_user ON wardwatch.campaign_members(user_id);
CREATE TABLE wardwatch.photos (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    workspace_id uuid NOT NULL REFERENCES wardwatch.workspaces(id),
    owner_id uuid NOT NULL REFERENCES wardwatch.profiles(user_id),
    campaign_id uuid,
    object_key text NOT NULL UNIQUE CHECK (length(object_key) BETWEEN 1 AND 512),
    kind text NOT NULL CHECK (kind IN ('initial','repair')),
    state text NOT NULL DEFAULT 'raw' CHECK (state IN ('raw','ready','rejected')),
    sha256 text CHECK (sha256 ~ '^[a-f0-9]{64}$'),
    byte_size integer CHECK (byte_size BETWEEN 1 AND 10485760),
    width integer CHECK (width BETWEEN 1 AND 10000),
    height integer CHECK (height BETWEEN 1 AND 10000),
    created_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (campaign_id,workspace_id) REFERENCES wardwatch.campaigns(id,workspace_id),
    CHECK (state <> 'ready' OR (sha256 IS NOT NULL AND byte_size IS NOT NULL
        AND width IS NOT NULL AND height IS NOT NULL AND width::bigint*height <= 25000000))
);
CREATE INDEX photos_campaign ON wardwatch.photos(campaign_id);
CREATE TABLE wardwatch.analysis_jobs (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    campaign_id uuid NOT NULL,
    workspace_id uuid NOT NULL,
    requester_id uuid NOT NULL REFERENCES wardwatch.profiles(user_id),
    input_hash text NOT NULL CHECK (input_hash ~ '^[a-f0-9]{64}$'),
    input_version integer NOT NULL CHECK (input_version > 0),
    workflow_version text NOT NULL CHECK (length(workflow_version) BETWEEN 1 AND 80),
    status text NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending','running','completed','failed','stale')),
    attempts integer NOT NULL DEFAULT 0 CHECK (attempts BETWEEN 0 AND 3),
    lease_until timestamptz,
    lease_token uuid,
    error_code text,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (campaign_id,workspace_id) REFERENCES wardwatch.campaigns(id,workspace_id),
    UNIQUE (campaign_id,input_hash,workflow_version),
    CHECK (status <> 'running' OR (lease_until IS NOT NULL AND lease_token IS NOT NULL AND attempts > 0))
);
CREATE INDEX analysis_jobs_pending ON wardwatch.analysis_jobs(status,lease_until);
CREATE TABLE wardwatch.analysis_results (
    job_id uuid PRIMARY KEY REFERENCES wardwatch.analysis_jobs(id),
    proposal jsonb NOT NULL CHECK (jsonb_typeof(proposal) = 'object'),
    prompt_version text NOT NULL,
    model_version text NOT NULL,
    model_calls integer NOT NULL CHECK (model_calls BETWEEN 0 AND 6),
    tool_calls integer NOT NULL CHECK (tool_calls BETWEEN 0 AND 4),
    input_tokens integer NOT NULL CHECK (input_tokens >= 0),
    output_tokens integer NOT NULL CHECK (output_tokens >= 0),
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE wardwatch.review_decisions (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    campaign_id uuid NOT NULL REFERENCES wardwatch.campaigns(id),
    reviewer_id uuid NOT NULL REFERENCES wardwatch.profiles(user_id),
    action text NOT NULL CHECK (action IN
        ('acknowledge','start_progress','submit_repair','start_review','resolve','reopen','link_duplicate')),
    reason text NOT NULL CHECK (length(reason) BETWEEN 1 AND 2000),
    expected_version integer NOT NULL CHECK (expected_version > 0),
    analysis_job_id uuid REFERENCES wardwatch.analysis_jobs(id),
    idempotency_key uuid NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (campaign_id,reviewer_id,idempotency_key)
);
CREATE TABLE wardwatch.verification_votes (
    campaign_id uuid NOT NULL REFERENCES wardwatch.campaigns(id),
    user_id uuid NOT NULL REFERENCES wardwatch.profiles(user_id),
    review_round integer NOT NULL CHECK (review_round > 0),
    outcome text NOT NULL CHECK (outcome IN ('appears_repaired','needs_review')),
    evidence_photo_id uuid REFERENCES wardwatch.photos(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (campaign_id,user_id,review_round)
);
CREATE TABLE wardwatch.campaign_events (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    campaign_id uuid NOT NULL REFERENCES wardwatch.campaigns(id),
    actor_id uuid NOT NULL REFERENCES wardwatch.profiles(user_id),
    action text NOT NULL CHECK (length(action) BETWEEN 1 AND 80),
    from_status text,
    to_status text,
    campaign_version integer NOT NULL CHECK (campaign_version > 0),
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX campaign_events_campaign ON wardwatch.campaign_events(campaign_id,created_at,id);
CREATE TABLE wardwatch.job_outbox (
    job_id uuid PRIMARY KEY REFERENCES wardwatch.analysis_jobs(id),
    state text NOT NULL DEFAULT 'pending' CHECK (state IN ('pending','dispatched','failed')),
    dispatch_attempts integer NOT NULL DEFAULT 0 CHECK (dispatch_attempts >= 0),
    next_attempt_at timestamptz NOT NULL DEFAULT now(),
    last_error_code text,
    created_at timestamptz NOT NULL DEFAULT now()
);

-- Actual API authorization, limited runtime-role grants, Supabase Auth integration,
-- lifecycle transitions and append-only enforcement are later layers, not provided here.
REVOKE ALL ON ALL TABLES IN SCHEMA wardwatch FROM PUBLIC;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA wardwatch FROM PUBLIC;
