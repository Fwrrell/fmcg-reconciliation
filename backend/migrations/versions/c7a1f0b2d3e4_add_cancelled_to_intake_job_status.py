from alembic import op

revision = "c7a1f0b2d3e4"
down_revision = "affc1dd8e291"
branch_labels = None
depends_on = None


def upgrade():
    op.drop_constraint("job_status_check", "intake_job", type_="check")
    op.create_check_constraint(
        "job_status_check",
        "intake_job",
        "status IN ('QUEUED', 'RUNNING', 'PAUSED', 'COMPLETED', 'FAILED', 'CANCELLED')",
    )


def downgrade():
    op.drop_constraint("job_status_check", "intake_job", type_="check")
    op.create_check_constraint(
        "job_status_check",
        "intake_job",
        "status IN ('QUEUED', 'RUNNING', 'PAUSED', 'COMPLETED', 'FAILED')",
    )
