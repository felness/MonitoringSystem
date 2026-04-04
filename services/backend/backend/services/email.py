import smtplib
import ssl
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from shared.logging import get_logger
from backend.core.config import settings

logger = get_logger(__name__)

SMTP_TIMEOUT = 15


def _build_verification_html(verification_url: str) -> str:
    return f"""\
    <html>
    <body style="font-family: 'Segoe UI', sans-serif; background: #f4f6f8; padding: 40px;">
      <div style="max-width: 520px; margin: auto; background: #fff; border-radius: 12px; padding: 40px; box-shadow: 0 2px 12px rgba(0,0,0,.08);">
        <h2 style="color: #1e293b; margin-top: 0;">Подтверждение email</h2>
        <p style="color: #475569; font-size: 15px;">
          Спасибо за регистрацию в <b>Reputation Monitor</b>!<br>
          Нажмите кнопку ниже для подтверждения вашей почты:
        </p>
        <a href="{verification_url}"
           style="display: inline-block; margin: 24px 0; padding: 12px 32px;
                  background: #2563eb; color: #fff; text-decoration: none;
                  border-radius: 8px; font-weight: 600; font-size: 15px;">
          Подтвердить email
        </a>
        <p style="color: #94a3b8; font-size: 13px;">
          Если кнопка не работает, скопируйте ссылку:<br>
          <a href="{verification_url}" style="color: #2563eb;">{verification_url}</a>
        </p>
      </div>
    </body>
    </html>
    """


def _send_email(to_email: str, subject: str, html: str) -> None:
    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = settings.smtp_from_email
    msg["To"] = to_email
    msg.attach(MIMEText(html, "html"))

    try:
        context = ssl.create_default_context()

        if settings.smtp_use_ssl:
            server = smtplib.SMTP_SSL(
                settings.smtp_host,
                settings.smtp_port,
                context=context,
                timeout=SMTP_TIMEOUT,
            )
        else:
            server = smtplib.SMTP(
                settings.smtp_host,
                settings.smtp_port,
                timeout=SMTP_TIMEOUT,
            )
            server.ehlo()
            if settings.smtp_use_tls:
                server.starttls(context=context)
                server.ehlo()

        if settings.smtp_user:
            server.login(settings.smtp_user, settings.smtp_password)

        server.sendmail(settings.smtp_from_email, to_email, msg.as_string())
        server.quit()
        logger.info("email_sent", to=to_email, subject=subject)
    except Exception:
        logger.error("email_send_failed", to=to_email, subject=subject, exc_info=True)


def send_verification_email(to_email: str, token: str) -> None:
    verification_url = f"{settings.frontend_url}/verify-email?token={token}"
    html = _build_verification_html(verification_url)
    _send_email(to_email, "Подтверждение email — Reputation Monitor", html)
