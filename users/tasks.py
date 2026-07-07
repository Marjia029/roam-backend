import logging

from celery import shared_task
from django.conf import settings
from django.core.mail import send_mail

logger = logging.getLogger("roam")

SUBJECTS = {
    "registration": "Your Roam verification code",
    "password_reset": "Your Roam password reset code",
}


@shared_task(autoretry_for=(Exception,), retry_backoff=True, max_retries=3)
def send_otp_email(otp_id):
    from users.models import EmailOTP

    try:
        otp = EmailOTP.objects.select_related("user").get(pk=otp_id)
    except EmailOTP.DoesNotExist:
        logger.error("send_otp_email: OTP %s no longer exists, skipping", otp_id)
        return

    send_mail(
        subject=SUBJECTS[otp.purpose],
        message=(
            f"Hi {otp.user.username},\n\n"
            f"Your code is: {otp.code}\n"
            f"It expires in {settings.OTP_EXPIRY_MINUTES} minutes."
        ),
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[otp.user.email],
    )
    logger.info("Sent %s OTP email to user %s", otp.purpose, otp.user_id)
