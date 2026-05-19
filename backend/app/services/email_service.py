import logging
import smtplib
from datetime import datetime
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

from app.config import smtp_settings

logger = logging.getLogger("studypilot.email")

WEEKDAY_CN = {0: "周一", 1: "周二", 2: "周三", 3: "周四", 4: "周五", 5: "周六", 6: "周日"}


def send_email(to: str, subject: str, body: str, html: bool = False) -> bool:
    """Send a plain-text or HTML email. Returns True on success, False on failure."""
    msg = MIMEMultipart()
    msg["From"] = smtp_settings.SMTP_USER
    msg["To"] = to
    msg["Subject"] = subject
    msg.attach(MIMEText(body, "html" if html else "plain", "utf-8"))

    try:
        with smtplib.SMTP(smtp_settings.SMTP_HOST, smtp_settings.SMTP_PORT, timeout=15) as server:
            server.starttls()
            server.login(smtp_settings.SMTP_USER, smtp_settings.SMTP_PASSWORD)
            server.send_message(msg)
        logger.info("Email sent to %s: %s", to, subject)
        return True
    except smtplib.SMTPAuthenticationError:
        logger.error("SMTP authentication failed — check SMTP_USER / SMTP_PASSWORD")
    except smtplib.SMTPConnectError:
        logger.error("Cannot connect to SMTP server %s:%s", smtp_settings.SMTP_HOST, smtp_settings.SMTP_PORT)
    except smtplib.SMTPException as e:
        logger.error("SMTP error sending to %s: %s", to, e)
    except OSError as e:
        logger.error("Network error sending email: %s", e)
    return False


def _format_date_cn(date_str: str) -> str:
    """Convert 'YYYY-MM-DD' to 'X月X日（周X）' format."""
    try:
        dt = datetime.strptime(date_str, "%Y-%m-%d")
        return f"{dt.month}月{dt.day}日（{WEEKDAY_CN[dt.weekday()]}）"
    except (ValueError, TypeError):
        return date_str


def send_daily_plan(
    plan: dict,
    assignments: list[dict] | None = None,
    recipient_name: str = "舰长",
    to: str | None = None,
) -> bool:
    """Build and send a detailed HTML daily-plan email.

    Args:
        plan: {
            "plan_name": "学习计划",
            "daily_schedule": [
                {"date": "YYYY-MM-DD", "tasks": [{"title": "...", "time_block": "HH:MM-HH:MM", "estimated_minutes": N}]}
            ],
            "summary": "..."
        }
        assignments: [{"title": "...", "due_date": "YYYY-MM-DD..."}, ...]
        recipient_name: display name for the greeting
        to: override recipient email (defaults to NOTIFICATION_EMAIL)
    """
    to = to or smtp_settings.NOTIFICATION_EMAIL
    if not to:
        logger.warning("NOTIFICATION_EMAIL not configured — skipping daily plan email")
        return False

    plan_name = plan.get("plan_name", "学习计划") if isinstance(plan, dict) else "学习计划"
    daily_schedule = plan.get("daily_schedule", []) if isinstance(plan, dict) else []
    summary = plan.get("summary", "") if isinstance(plan, dict) else ""
    motivation = plan.get("motivation", "") if isinstance(plan, dict) else ""

    # Build motivation block
    motivation_html = ""
    if motivation:
        motivation_html = (
            '<div style="margin:16px 0; padding:12px; background:#f0f7ff; border-radius:8px; border-left:4px solid #1a73e8;">'
            '<h3 style="margin:0 0 6px; color:#1a73e8;">📌 为什么要做这个计划？</h3>'
            f'<p style="margin:0; color:#333; line-height:1.6;">{motivation}</p>'
            "</div>"
        )

    # Build daily schedule rows
    schedule_html = ""
    if daily_schedule:
        schedule_html += '<div style="margin: 16px 0;">'
        for day in daily_schedule:
            date_str = day.get("date", "")
            day_label = _format_date_cn(date_str) if date_str else "待定日期"
            schedule_html += f'<h3 style="margin: 12px 0 6px; color: #1a73e8;">{day_label}</h3>'
            tasks = day.get("tasks", [])
            if tasks:
                schedule_html += (
                    '<table style="width:100%; border-collapse:collapse; margin-bottom:8px;">'
                    '<tr style="background:#f0f4ff;">'
                    '<th style="padding:8px; text-align:left; border-bottom:1px solid #d0d7de;">时间</th>'
                    '<th style="padding:8px; text-align:left; border-bottom:1px solid #d0d7de;">任务</th>'
                    '<th style="padding:8px; text-align:right; border-bottom:1px solid #d0d7de;">时长</th>'
                    "</tr>"
                )
                for t in tasks:
                    time_block = t.get("time_block", "待定")
                    title = t.get("title", "")
                    minutes = t.get("estimated_minutes", 0)
                    duration = f"{minutes}分钟" if minutes else ""
                    schedule_html += (
                        "<tr>"
                        f'<td style="padding:6px 8px; border-bottom:1px solid #e8eaed;">{time_block}</td>'
                        f'<td style="padding:6px 8px; border-bottom:1px solid #e8eaed;">{title}</td>'
                        f'<td style="padding:6px 8px; text-align:right; border-bottom:1px solid #e8eaed;">{duration}</td>'
                        "</tr>"
                    )
                schedule_html += "</table>"
            else:
                schedule_html += '<p style="color:#888; margin:4px 0;">暂无安排</p>'
        schedule_html += "</div>"
    elif summary:
        schedule_html += (
            f'<p style="margin:12px 0; white-space:pre-wrap;">{summary}</p>'
        )

    # Build upcoming deadline section
    deadline_html = ""
    upcoming: list[dict] = []
    now = datetime.now()
    if assignments:
        for a in assignments:
            due_str = a.get("due_date", "")
            if due_str:
                try:
                    due_dt = datetime.fromisoformat(due_str.replace("Z", "+00:00"))
                    if (due_dt - now).total_seconds() < 7 * 24 * 3600 and due_dt > now:
                        upcoming.append(a)
                except (ValueError, TypeError):
                    pass

    if upcoming:
        upcoming.sort(key=lambda a: a.get("due_date", ""))
        deadline_html += (
            '<div style="margin:16px 0; padding:12px; background:#fff8e1; border-radius:8px; border-left:4px solid #ff9800;">'
            '<h3 style="margin:0 0 8px; color:#e65100;">⏰ 即将到期作业</h3>'
            "<ul style=\"margin:0; padding-left:20px;\">"
        )
        for a in upcoming:
            due_str = a.get("due_date", "")[:10]
            deadline_html += (
                f'<li style="margin:4px 0;">'
                f'<strong>{a.get("title", "")}</strong>'
                f'（{a.get("course_name", "")}）' if a.get("course_name") else ""
                f' — 截止：{due_str}'
                f"</li>"
            )
        deadline_html += "</ul></div>"

    # Build full HTML
    body_html = f"""<html>
<head><meta charset="utf-8"></head>
<body style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; max-width:600px; margin:0 auto; padding:20px; background:#f8f9fa;">
  <div style="background:#fff; border-radius:12px; padding:24px; box-shadow:0 1px 3px rgba(0,0,0,0.1);">
    <h2 style="margin:0 0 4px; color:#1a73e8;">🛸 StudyPilot · 学习领航员 — {plan_name}</h2>
    <p style="margin:0 0 20px; color:#555;">{recipient_name}，您好！以下是今日学习航线，请过目：</p>

    {motivation_html}
    {schedule_html}
    {deadline_html}

    <hr style="border:none; border-top:1px solid #e8eaed; margin:20px 0;">
    <p style="color:#888; font-size:13px; text-align:center;">祝舰长航行顺利！<br>— 你的学习策略师</p>
  </div>
</body>
</html>"""

    # Build date-based subject line to avoid week-number hallucination
    now = datetime.now()
    subject = f"StudyPilot · 领航员 — {now.month}月{now.day}日 学习航线"
    return send_email(to, subject, body_html, html=True)


def send_deadline_alert(task_title: str, due_time: str) -> bool:
    """Send a deadline-alert email for a task nearing its due date."""
    to = smtp_settings.NOTIFICATION_EMAIL
    if not to:
        logger.warning("NOTIFICATION_EMAIL not configured — skipping deadline alert")
        return False

    subject = f"StudyPilot ⚠️ 截止日期提醒 — {task_title}"
    lines = [
        "⚠️ 学习任务截止日期临近！",
        "",
        f"📌 任务：{task_title}",
        f"⏰ 截止时间：{due_time}",
        "",
        "请尽快完成该任务，避免超期。",
        "— StudyPilot",
    ]
    return send_email(to, subject, "\n".join(lines))
