# def extract_domain_parts(email: str) -> tuple[str, str | None]:
#     """
#     Splits an email into (root_domain, subdomain_or_None).

#     Examples:
#         alice@acme.com              → ("acme.com", None)
#         bob@engineering.acme.com   → ("acme.com", "engineering")
#         x@a.b.acme.com             → ("acme.com", "a.b")  ← everything before last two parts
#     """
#     local, full_domain = email.strip().lower().split("@", 1)
#     parts = full_domain.split(".")

#     # A plain domain has exactly 2 parts: ["acme", "com"]
#     if len(parts) <= 2:
#         return full_domain, None

#     # Root domain is always the last two parts
#     root_domain = ".".join(parts[-2:])          # "acme.com"
#     subdomain   = ".".join(parts[:-2])          # "engineering"  or  "a.b"
#     return root_domain, subdomain

def extract_domain_parts(email: str) -> tuple[str, str | None]:
    """
    Splits an email into (domain, subdomain_or_None).
    Domain = the part before the first dot in the email's domain section.
    Subdomain = everything after the first dot.

    Examples:
        john@tcs.org        → ("tcs", "org")
        xyz@tcs.org.in      → ("tcs", "org.in")
        alice@acme.com      → ("acme", "com")
        bob@mail.acme.com   → ("mail", "acme.com")
    """
    _, full_domain = email.strip().lower().split("@", 1)
    
    dot_index = full_domain.find(".")
    
    if dot_index == -1:
        # No dot at all — treat entire thing as domain, no subdomain
        return full_domain, None
    
    domain    = full_domain[:dot_index]           # "tcs"
    subdomain = full_domain[dot_index + 1:]       # "org" or "org.in"
    
    return domain, subdomain


PUBLIC_DOMAINS = {
    "gmail.com", "googlemail.com",
    "outlook.com", "hotmail.com", "live.com", "msn.com",
    "yahoo.com", "yahoo.in", "yahoo.co.uk", "yahoo.co.in",
    "icloud.com", "me.com", "mac.com",
    "protonmail.com", "proton.me",
    "zoho.com",
    "aol.com",
    "rediffmail.com",
    "yandex.com", "yandex.ru",
    "tutanota.com",
    "gmx.com", "gmx.net",
}

def is_public_domain(email: str) -> bool:
    """
    Returns True if the email belongs to a common public provider
    like Gmail, Outlook, Yahoo, etc.
    These users are never subject to domain restrictions.
    """
    full_domain = email.strip().lower().split("@")[-1]  # e.g. "gmail.com"
    return full_domain in PUBLIC_DOMAINS