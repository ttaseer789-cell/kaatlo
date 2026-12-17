"""Add processing telemetry fields to projects and create clips table.

Revision ID: 0002_processing_and_clips
Revises: 0001_initial_core
Create Date: 2026-12-16
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0002_processing_and_clips"
down_revision = "0001_initial_core"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("projects", sa.Column("detected_language", sa.String(length=16), nullable=True))
    op.add_column("projects", sa.Column("language_probability", sa.Float(), nullable=True))
    op.add_column("projects", sa.Column("transcript_warning", sa.Text(), nullable=True))
    op.add_column("projects", sa.Column("transcript_json", sa.JSON(), nullable=True))
    op.add_column("projects", sa.Column("ai_provider_used", sa.String(length=64), nullable=True))
    op.add_column("projects", sa.Column("ai_model_used", sa.String(length=120), nullable=True))
    op.add_column(
        "projects",
        sa.Column("processing_attempts", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column("projects", sa.Column("transcription_seconds", sa.Float(), nullable=True))
    op.add_column(
        "projects",
        sa.Column("llm_calls", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column(
        "projects",
        sa.Column("processing_minutes_billed", sa.Float(), server_default="0.0", nullable=False),
    )
    op.add_column(
        "projects",
        sa.Column("status_history", sa.JSON(), server_default="[]", nullable=False),
    )

    op.create_table(
        "clips",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("clip_index", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("start_seconds", sa.Float(), nullable=False),
        sa.Column("end_seconds", sa.Float(), nullable=False),
        sa.Column("duration_seconds", sa.Float(), nullable=False),
        sa.Column("sentence_start_idx", sa.Integer(), nullable=False),
        sa.Column("sentence_end_idx", sa.Integer(), nullable=False),
        sa.Column("value_score", sa.Float(), nullable=False),
        sa.Column("score_breakdown", sa.JSON(), nullable=False),
        sa.Column("selection_reason", sa.Text(), nullable=False),
        sa.Column("key_takeaway", sa.Text(), nullable=True),
        sa.Column("context_risk", sa.String(length=16), nullable=False),
        sa.Column("context_reason", sa.Text(), nullable=False),
        sa.Column("context_suggested_fix", sa.Text(), nullable=True),
        sa.Column("context_auto_fix_applied", sa.Boolean(), nullable=False),
        sa.Column("transcript_excerpt", sa.Text(), nullable=False),
        sa.Column("captions_json", sa.JSON(), nullable=False),
        sa.Column("caption_style", sa.JSON(), nullable=False),
        sa.Column("full_video_note", sa.Text(), nullable=False),
        sa.Column("end_card_text", sa.String(length=200), nullable=True),
        sa.Column("video_storage_key", sa.String(length=512), nullable=False),
        sa.Column("srt_storage_key", sa.String(length=512), nullable=False),
        sa.Column("vtt_storage_key", sa.String(length=512), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_clips_project_id"), "clips", ["project_id"], unique=False)
    op.create_index(op.f("ix_clips_user_id"), "clips", ["user_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_clips_user_id"), table_name="clips")
    op.drop_index(op.f("ix_clips_project_id"), table_name="clips")
    op.drop_table("clips")
    op.drop_column("projects", "status_history")
    op.drop_column("projects", "processing_minutes_billed")
    op.drop_column("projects", "llm_calls")
    op.drop_column("projects", "transcription_seconds")
    op.drop_column("projects", "processing_attempts")
    op.drop_column("projects", "ai_model_used")
    op.drop_column("projects", "ai_provider_used")
    op.drop_column("projects", "transcript_json")
    op.drop_column("projects", "transcript_warning")
    op.drop_column("projects", "language_probability")
    op.drop_column("projects", "detected_language")
