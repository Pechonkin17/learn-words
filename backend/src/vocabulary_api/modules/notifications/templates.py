def verification_email(code: str, expires_in_minutes: int) -> tuple[str, str]:
    subject = "Verify your Learn Words account"
    body = (
        "Use the following code to verify your email address:\n\n"
        f"{code}\n\n"
        f"This code expires in {expires_in_minutes} minutes."
    )
    return subject, body
