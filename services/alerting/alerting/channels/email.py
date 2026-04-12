"""
EmailChannel — асинхронная отправка email-уведомлений об алертах.

Используется aiosmtplib для неблокирующей отправки через Brevo SMTP.
При ошибке отправки логирует warning, но не прерывает основной pipeline.
"""
from __future__ import annotations

from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

import aiosmtplib

from shared.logging import get_logger

logger = get_logger(__name__)


# ── HTML-шаблон ─────────────────────────────────────────────────────────────

_ALERT_COLORS = {
    "score_drop": ("#dc2626", "#fef2f2", "Падение скора"),
    "negative_spike": ("#ea580c", "#fff7ed", "Всплеск негатива"),
}


def _build_alert_html(
    alert_type: str,
    title: str,
    message: str,
    company_name: str | None,
) -> str:
    color, bg_color, badge_label = _ALERT_COLORS.get(
        alert_type, ("#6b7280", "#f9fafb", "Уведомление")
    )

    company_block = ""
    if company_name:
        company_block = f"""
        <tr>
          <td style="padding: 0 32px 16px;">
            <span style="color: #64748b; font-size: 13px;">Компания:</span>
            <span style="color: #1e293b; font-size: 13px; font-weight: 600;"> {company_name}</span>
          </td>
        </tr>
        """

    return f"""\
<!DOCTYPE html>
<html lang="ru">
<head><meta charset="UTF-8"></head>
<body style="margin:0; padding:0; background:#f1f5f9; font-family:'Segoe UI',Roboto,sans-serif;">
  <table width="100%" cellpadding="0" cellspacing="0" style="padding:40px 16px;">
    <tr>
      <td align="center">
        <table width="560" cellpadding="0" cellspacing="0"
               style="background:#fff; border-radius:12px; box-shadow:0 2px 12px rgba(0,0,0,.06);">
          <!-- Header -->
          <tr>
            <td style="padding:32px 32px 24px; border-bottom:1px solid #e2e8f0;">
              <table width="100%" cellpadding="0" cellspacing="0">
                <tr>
                  <td>
                    <span style="display:inline-block; background:#1e40af; color:#fff;
                                 padding:6px 14px; border-radius:8px; font-size:14px;
                                 font-weight:700; letter-spacing:.5px;">RM</span>
                    <span style="margin-left:12px; color:#1e293b; font-size:16px;
                                 font-weight:600; vertical-align:middle;">Reputation Monitor</span>
                  </td>
                </tr>
              </table>
            </td>
          </tr>
          <!-- Badge -->
          <tr>
            <td style="padding:24px 32px 12px;">
              <span style="display:inline-block; background:{bg_color}; color:{color};
                           padding:4px 12px; border-radius:6px; font-size:12px;
                           font-weight:600; border:1px solid {color}20;">
                {badge_label}
              </span>
            </td>
          </tr>
          <!-- Title -->
          <tr>
            <td style="padding:8px 32px 8px;">
              <h2 style="margin:0; color:#1e293b; font-size:18px; font-weight:700;">
                {title}
              </h2>
            </td>
          </tr>
          <!-- Company -->
          {company_block}
          <!-- Message -->
          <tr>
            <td style="padding:8px 32px 32px;">
              <p style="margin:0; color:#475569; font-size:14px; line-height:1.6;">
                {message}
              </p>
            </td>
          </tr>
          <!-- Footer -->
          <tr>
            <td style="padding:20px 32px; background:#f8fafc; border-top:1px solid #e2e8f0;
                        border-radius:0 0 12px 12px;">
              <p style="margin:0; color:#94a3b8; font-size:11px; text-align:center;">
                Это автоматическое уведомление системы мониторинга репутации.<br>
                Настроить алерты можно в личном кабинете в разделе «Профиль».
              </p>
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>
"""


# ── EmailChannel ─────────────────────────────────────────────────────────────

class EmailChannel:
    """Асинхронный канал отправки email-уведомлений через SMTP."""

    def __init__(
        self,
        smtp_host: str,
        smtp_port: int,
        smtp_use_tls: bool,
        smtp_user: str,
        smtp_password: str,
        smtp_from_email: str,
        smtp_from_name: str,
    ) -> None:
        self._host = smtp_host
        self._port = smtp_port
        self._use_tls = smtp_use_tls
        self._user = smtp_user
        self._password = smtp_password
        self._from_email = smtp_from_email
        self._from_name = smtp_from_name
        self._enabled = bool(smtp_user and smtp_password)

        if not self._enabled:
            logger.warning("email_channel_disabled", reason="SMTP credentials not configured")

    async def send_alert(
        self,
        user_email: str,
        alert_type: str,
        title: str,
        message: str,
        company_name: str | None = None,
    ) -> None:
        """Отправить email с алертом. При ошибке логирует warning, не бросает исключение."""
        if not self._enabled:
            return

        try:
            html = _build_alert_html(alert_type, title, message, company_name)

            msg = MIMEMultipart("alternative")
            msg["Subject"] = title
            msg["From"] = f"{self._from_name} <{self._from_email}>"
            msg["To"] = user_email
            msg.attach(MIMEText(html, "html", "utf-8"))

            await aiosmtplib.send(
                msg,
                hostname=self._host,
                port=self._port,
                start_tls=self._use_tls,
                username=self._user,
                password=self._password,
                timeout=15,
            )

            logger.info("alert_email_sent", to=user_email, alert_type=alert_type)

        except Exception:
            logger.warning(
                "alert_email_failed",
                to=user_email,
                alert_type=alert_type,
                exc_info=True,
            )
