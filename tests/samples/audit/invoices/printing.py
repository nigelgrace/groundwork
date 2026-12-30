"""Turn an invoice into a page to print."""

from html import escape
from pathlib import Path

VAT_RATE = 0.175


def write_page(invoice: dict, path: Path) -> Path:
    """Write the page and return its path."""
    rows = "".join(
        f"<tr><td>{escape(name)}</td><td>£{price * (1 + VAT_RATE):.2f}</td></tr>"
        for name, price in invoice["lines"]
    )
    customer = escape(invoice["customer"])
    page = f"<h1>Invoice {invoice['number']}</h1><p>{customer}</p><table>{rows}</table>"
    path.write_text(page + f"<p>Total: £{invoice['total']:.2f}</p>", encoding="utf-8")
    return path
