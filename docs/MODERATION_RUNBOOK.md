# AfterClass Human Moderation Runbook (Closed Beta)

## 1. Scope & Honesty Notice

- AfterClass does **not** use automated AI content moderation or automated government-ID / age verification.
- Self-declared birth dates and institutional email ownership do **not** independently prove legal adulthood or real-world identity.
- All abuse reports and pose-verification requests are reviewed by authorized campus human moderators (`is_admin=True`, scoped to their own `campus_id`).

## 2. Daily Moderation Workflow

1. **Triage Priority**:
   - **P0 (Immediate, <1 hour)**: `underage`, `threats`, `unwanted_sexual_content`.
   - **P1 (Same day)**: `harassment`, `impersonation`, `fake_profile`.
   - **P2 (24–48 hours)**: `spam`, `inappropriate_content`, `other`.
2. **Reviewing Reports (`Admin -> Moderation Reports`)**:
   - Inspect category, reporter details, and target handle.
   - If `underage` is credible, immediately resolve with `action_taken` + **Suspend User** (revokes sessions and closes active WebSockets).
   - Record clear `admin_notes` (logged to `admin_audit_logs`).
3. **Manual Photo Verification (`Admin -> Photo Verifications`)**:
   - Compare the private pose selfie against the student's current cover photo.
   - Approve only if the pose matches the prompt and clearly depicts the same person as the cover photo.
   - Reject with a specific reason so the student can resubmit.
   - Verification evidence files are automatically deleted from storage immediately after review.
4. **Escalation**:
   - Severe threats, non-consensual intimate imagery, or suspected minor safety issues must be escalated immediately to campus student-welfare/security authorities per institutional policy.
