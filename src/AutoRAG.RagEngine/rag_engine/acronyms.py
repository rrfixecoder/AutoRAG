from __future__ import annotations
import re

# EASA Acronym Glossary
EASA_GLOSSARY = {
    # Case-insensitive expansions (safe, non-common words)
    "camo": ("CAMO", "Continuing Airworthiness Management Organisation"),
    "arc": ("ARC", "Airworthiness Review Certificate"),
    "amp": ("AMP", "Aircraft Maintenance Programme"),
    "amc": ("AMC", "Acceptable Means of Compliance"),
    "gm": ("GM", "Guidance Material"),
    "sms": ("SMS", "Safety Management System"),
    "mel": ("MEL", "Minimum Equipment List"),
    "dto": ("DTO", "Declared Training Organisation"),
    "ato": ("ATO", "Approved Training Organisation"),
    "cofa": ("CofA", "Certificate of Airworthiness"),
    "adr": ("ADR", "Aerodromes"),
    "isms": ("ISMS", "Information Security Management System"),
    
    # Case-sensitive expansions (short or conflict with common words like "ad", "ir")
    "IR": ("IR", "Implementing Rules"),
    "AD": ("AD", "Airworthiness Directive"),
    "SB": ("SB", "Service Bulletin"),
    "IS": ("IS", "Information Security"),
}

def expand_query(question: str) -> str:
    """
    Expands common EASA acronyms in the query to improve semantic and keyword retrieval.
    Does not expand acronyms that are part of regulatory codes (e.g. CAMO.A.160).
    """
    expanded = question
    
    # Process case-insensitive glossary first
    for key, (acronym, expansion) in EASA_GLOSSARY.items():
        if key.islower():
            # Match case-insensitively but exclude dots followed by letters/numbers to avoid matching codes like CAMO.A.160
            pattern = rf'\b(?<![a-zA-Z0-9]\.){key}(?!\.[a-zA-Z0-9])\b'
            matches = list(re.finditer(pattern, expanded, re.IGNORECASE))
            # Replace backwards to preserve indices
            for match in reversed(matches):
                start, end = match.span()
                matched_text = expanded[start:end]
                # Replace with: Original (Expansion)
                expanded = expanded[:start] + f"{matched_text} ({expansion})" + expanded[end:]
        else:
            # Process case-sensitive acronyms
            pattern = rf'\b(?<![a-zA-Z0-9]\.){key}(?!\.[a-zA-Z0-9])\b'
            matches = list(re.finditer(pattern, expanded))
            for match in reversed(matches):
                start, end = match.span()
                matched_text = expanded[start:end]
                expanded = expanded[:start] + f"{matched_text} ({expansion})" + expanded[end:]
                
    return expanded
