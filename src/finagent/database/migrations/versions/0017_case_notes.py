"""Add append-only case notes. Revision 0017."""

from alembic import op

from finagent.database.grants import apply_app_grants

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE case_notes (
            id UUID PRIMARY KEY,
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
            case_id UUID NOT NULL,
            author_id UUID NOT NULL,
            follow_up_to UUID,
            created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(),
            CONSTRAINT uq_case_notes_tenant_id UNIQUE (tenant_id, id),
            CONSTRAINT uq_case_notes_case_id UNIQUE (tenant_id, case_id, id),
            CONSTRAINT fk_case_notes_case FOREIGN KEY (tenant_id, case_id) REFERENCES cases (tenant_id, id),
            CONSTRAINT fk_case_notes_author FOREIGN KEY (tenant_id, author_id) REFERENCES principals (tenant_id, id),
            CONSTRAINT fk_case_notes_followup FOREIGN KEY (tenant_id, case_id, follow_up_to) REFERENCES case_notes (tenant_id, case_id, id),
            CONSTRAINT ck_case_notes_no_self_followup CHECK (follow_up_to IS NULL OR follow_up_to <> id)
        )
    """)
    op.execute("CREATE INDEX ix_case_notes_case_created ON case_notes (tenant_id, case_id, created_at, id)")
    op.execute("""
        CREATE TABLE case_note_payloads (
            id UUID PRIMARY KEY,
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
            note_id UUID NOT NULL,
            body TEXT NOT NULL,
            CONSTRAINT fk_case_note_payload_note FOREIGN KEY (tenant_id, note_id) REFERENCES case_notes (tenant_id, id),
            CONSTRAINT uq_case_note_payload UNIQUE (tenant_id, note_id),
            CONSTRAINT ck_case_note_payload_body CHECK (length(body) BETWEEN 1 AND 4000)
        )
    """)
    apply_app_grants(op.execute)


def downgrade() -> None:
    op.drop_table("case_note_payloads")
    op.drop_table("case_notes")
