import asyncio
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from app.celery_app import celery_app
from app.config import settings


async def _fetch_and_send(issue_id: int, project_id: int, org_id: int, database_name: str):
    from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
    from sqlalchemy.engine.url import URL
    from sqlalchemy.pool import NullPool
    from sqlalchemy import select
    from app.modules.issues.models import Issue
    from app.modules.organizations.models import OrganizationMembers
    from app.modules.auth.models import Users

    # ── 1. Fetch issue from tenant DB ──────────────────────────────────────────
    tenant_url = URL.create(
        drivername="mysql+aiomysql",
        username=settings.MYSQL_USER,
        password=settings.MYSQL_PASSWORD,
        host=settings.MYSQL_HOST,
        port=int(settings.MYSQL_PORT),
        database=database_name,
    )
    tenant_engine = create_async_engine(tenant_url, poolclass=NullPool)
    TenantSession = async_sessionmaker(tenant_engine, expire_on_commit=False)

    issue = None
    async with TenantSession() as tenant_db:
        result = await tenant_db.execute(select(Issue).where(Issue.id == issue_id))
        issue  = result.scalar_one_or_none()

    await tenant_engine.dispose()

    if not issue:
        return

    # ── 2. Fetch all org member emails from parent DB ──────────────────────────
    # FIX: create a fresh engine+session with NullPool instead of reusing the
    # module-level AsyncSessionLocal. The singleton engine is bound to the event
    # loop that was running when the FastAPI process started. Inside asyncio.run()
    # in a Celery prefork worker that is a *different* loop, so reusing it causes
    # "Event loop is closed" / "got Future attached to a different loop" errors.
    parent_url = URL.create(
        drivername="mysql+aiomysql",
        username=settings.MYSQL_USER,
        password=settings.MYSQL_PASSWORD,
        host=settings.MYSQL_HOST,
        port=int(settings.MYSQL_PORT),
        database=settings.MYSQL_MYDB,
    )
    parent_engine = create_async_engine(parent_url, poolclass=NullPool)
    ParentSession = async_sessionmaker(parent_engine, expire_on_commit=False)

    recipients = []
    async with ParentSession() as parent_db:
        members_result = await parent_db.execute(
            select(OrganizationMembers.user_id).where(
                OrganizationMembers.organization_id == org_id
            )
        )
        user_ids = [row[0] for row in members_result.all()]

        if user_ids:
            users_result = await parent_db.execute(
                select(Users.email, Users.name).where(
                    Users.id.in_(user_ids),
                    Users.is_active == True
                )
            )
            recipients = users_result.all()

    await parent_engine.dispose()

    if not recipients:
        return

    # ── 3. Build email ─────────────────────────────────────────────────────────
    base_url  = getattr(settings, "APP_BASE_URL", "http://localhost:8000")
    issue_url = f"{base_url}/projects/{project_id}/issues/{issue_id}"

    issue_type_label = {
        "delivery_failure":  "Delivery Failure",
        "filtered":          "Event Filtered",
        "destination_error": "Destination Error",
        "no_connections":    "No Active Connections",
    }.get(issue.issue_type, issue.issue_type)

    status_code_str = str(issue.response_status) if issue.response_status else "N/A (network/timeout)"

    html_body = f"""
<!DOCTYPE html>
<html>
<head>
  <style>
    body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; background:#f8fafc; margin:0; padding:0; }}
    .wrap {{ max-width:600px; margin:40px auto; background:#ffffff; border-radius:12px; overflow:hidden; box-shadow:0 4px 24px rgba(0,0,0,0.08); }}
    .header {{ background:linear-gradient(135deg,#0ea5e9,#6366f1); padding:32px; }}
    .header h1 {{ color:#fff; margin:0; font-size:20px; font-weight:700; }}
    .header p  {{ color:rgba(255,255,255,0.8); margin:6px 0 0; font-size:13px; }}
    .body {{ padding:32px; }}
    .badge {{ display:inline-block; padding:4px 12px; border-radius:20px; font-size:12px; font-weight:600;
              background:#fef2f2; color:#ef4444; border:1px solid #fecaca; margin-bottom:24px; }}
    .detail-row {{ display:flex; justify-content:space-between; padding:10px 0;
                   border-bottom:1px solid #f1f5f9; font-size:13px; }}
    .detail-label {{ color:#64748b; font-weight:500; }}
    .detail-value {{ color:#0f172a; font-weight:600; text-align:right; max-width:340px; word-break:break-all; }}
    .error-box {{ background:#fef2f2; border:1px solid #fecaca; border-radius:8px;
                  padding:14px 16px; margin:20px 0; font-size:13px; color:#b91c1c; line-height:1.5; }}
    .cta {{ text-align:center; margin:28px 0 0; }}
    .cta a {{ display:inline-block; padding:14px 32px; background:linear-gradient(135deg,#0ea5e9,#6366f1);
              color:#fff; text-decoration:none; border-radius:8px; font-weight:700; font-size:14px; }}
    .footer {{ padding:20px 32px; background:#f8fafc; font-size:12px; color:#94a3b8; text-align:center; }}
  </style>
</head>
<body>
  <div class="wrap">
    <div class="header">
      <h1>⚠️ New Issue Detected</h1>
      <p>Hookline — Webhook Infrastructure</p>
    </div>
    <div class="body">
      <div class="badge">{issue_type_label}</div>

      <div class="detail-row">
        <span class="detail-label">Connection</span>
        <span class="detail-value">{issue.connection_name or '—'}</span>
      </div>
      <div class="detail-row">
        <span class="detail-label">Destination URL</span>
        <span class="detail-value">{issue.destination_url or '—'}</span>
      </div>
      <div class="detail-row">
        <span class="detail-label">HTTP Status</span>
        <span class="detail-value">{status_code_str}</span>
      </div>
      <div class="detail-row">
        <span class="detail-label">First Occurred</span>
        <span class="detail-value">{issue.first_occurred_at.strftime('%Y-%m-%d %H:%M:%S UTC')}</span>
      </div>
      <div class="detail-row">
        <span class="detail-label">Event ID</span>
        <span class="detail-value">{issue.event_id}</span>
      </div>

      {'<div class="error-box">' + issue.error_message + '</div>' if issue.error_message else ''}

      <div class="cta">
        <a href="{issue_url}">View Issue →</a>
      </div>
    </div>
    <div class="footer">
      You are receiving this because you are a member of this organization.<br/>
      Hookline Webhook Platform
    </div>
  </div>
</body>
</html>
"""

    # ── 4. Send via SMTP ───────────────────────────────────────────────────────
    smtp_host = getattr(settings, "SMTP_HOST", None)
    if not smtp_host:
        print(f"[send_issue_email] SMTP not configured — skipping email for issue {issue_id}")
        return

    for email, name in recipients:
        try:
            msg = MIMEMultipart("alternative")
            msg["Subject"] = f"[Hookline] New Issue: {issue_type_label} — {issue.connection_name}"
            msg["From"]    = getattr(settings, "FROM_EMAIL", settings.SMTP_USER)
            msg["To"]      = email
            msg.attach(MIMEText(html_body, "html"))

            smtp_port = int(getattr(settings, "SMTP_PORT", 587))
            with smtplib.SMTP(smtp_host, smtp_port) as server:
                server.ehlo()
                server.starttls()
                server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
                server.sendmail(msg["From"], [email], msg.as_string())
        except Exception as e:
            print(f"[send_issue_email] Failed to send to {email}: {e}")


@celery_app.task(
    bind=True,
    name="app.tasks.send_issue_email.send_issue_email",
    max_retries=2,
    default_retry_delay=30,
    ignore_result=True,
)
def send_issue_email(self, issue_id: int, project_id: int, org_id: int, database_name: str):
    try:
        asyncio.run(_fetch_and_send(issue_id, project_id, org_id, database_name))
    except Exception as exc:
        raise self.retry(exc=exc)