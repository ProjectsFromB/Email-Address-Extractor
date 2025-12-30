import re
import os
import urllib.parse
import requests
from typing import Optional

# ==== CONFIGURATION ==== sudo proxychains python3 EAE-47-4.py
API_KEY = os.getenv("API_KEY", "[Put your key here]")
CSE_ID = os.getenv("CSE_ID", "[Put your ID here]")
QUERY = '"@gmail.com" OR "@yahoo.com" OR "@hotmail.com" site:facebook.com'
NUM_PAGES = 80  # how many pages to attempt (max 10 results per page index)
START_PAGE = int(os.getenv("START_PAGE", "1"))
OUTPUT_FILE = "emails.txt"

# ==== PROXY CONFIG ====
# PROXY_MODE can be "none", "ziny", "tor", or "tor+ziny"
# "ziny" → uses direct Ziny residential proxy
# "tor" → routes via local Tor SOCKS5
# "tor+ziny" → uses Tor chained into Ziny via Privoxy (localhost:8118)

PROXY_MODE = os.getenv("PROXY_MODE", "none")
PROXY = os.getenv("PROXY", "http://127.0.0.1:8118")

# Example if you want to switch later:
#   PROXY_MODE = "ziny"

# ========================

TOR_SOCKS_HOST = os.getenv("TOR_SOCKS_HOST", "127.0.0.1")
TOR_SOCKS_PORT = int(os.getenv("TOR_SOCKS_PORT", "9050"))


def extract_emails(text: str):
    """Regex extract emails."""
    email_pattern = r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}'
    return re.findall(email_pattern, text)


def build_requests_proxies(proxy_mode: str, proxy_string: Optional[str]):
    """Return proxies dict for requests, or None if no proxy."""
    if not proxy_mode or proxy_mode.lower() == "none":
        return None

    mode = proxy_mode.lower()

    if mode == "tor":
        socks_url = f"socks5h://{TOR_SOCKS_HOST}:{TOR_SOCKS_PORT}"
        return {"http": socks_url, "https": socks_url}

    elif mode == "tor+ziny":
        # Tor chained via Privoxy to Ziny (127.0.0.1:8118)
        return {"http": "http://127.0.0.1:8118", "https": "http://127.0.0.1:8118"}

    elif mode == "ziny":
        if not proxy_string:
            raise ValueError("PROXY must be set when PROXY_MODE='ziny'")

        # If it's a full URL already
        if proxy_string.startswith(("http://", "https://", "socks5://", "socks5h://")):
            return {"http": proxy_string, "https": proxy_string}

        # Parse host:port or host:port:user:pass
        parts = proxy_string.split(":")
        if len(parts) == 2:
            host, port = parts
            url = f"http://{host}:{port}"
        elif len(parts) >= 4:
            host, port, username, *password_parts = parts
            password = ":".join(password_parts)
            auth = f"{urllib.parse.quote(username)}:{urllib.parse.quote(password)}"
            url = f"http://{auth}@{host}:{port}"
        else:
            raise ValueError("Invalid Ziny proxy format. Use host:port:user:pass or full URL.")
        return {"http": url, "https": url}

    else:
        raise ValueError(f"Unknown PROXY_MODE: {proxy_mode}")


def google_search_via_requests(query: str, api_key: str, cse_id: str, start_index: int, proxies=None):
    """Call Google Custom Search JSON API using requests."""
    endpoint = "https://www.googleapis.com/customsearch/v1"
    params = {
        "key": api_key,
        "cx": cse_id,
        "q": query,
        "start": start_index,
        "num": 10
    }
    headers = {"User-Agent": "Mozilla/5.0 (compatible; script/1.0)"}
    resp = requests.get(endpoint, params=params, headers=headers, proxies=proxies, timeout=30)
    resp.raise_for_status()
    return resp.json().get("items", [])


def load_existing_emails(filename):
    if not os.path.exists(filename):
        return set()
    with open(filename, "r", encoding="utf-8") as f:
        return set(line.strip() for line in f if line.strip())


def save_emails(filename, emails_set):
    with open(filename, "w", encoding="utf-8") as f:
        for e in sorted(emails_set):
            f.write(e + "\n")


def main():
    try:
        proxies = build_requests_proxies(PROXY_MODE, PROXY)
    except Exception as e:
        print(f"[!] Proxy config error: {e}")
        return

    if proxies:
        print(f"[i] Using proxies: {proxies}")
    else:
        print("[i] No proxy in use.")

    found_emails = load_existing_emails(OUTPUT_FILE)
    print(f"[i] Starting from page {START_PAGE} (already saved {len(found_emails)} emails).")
    print("[i] New emails found:\n")

    for page in range(START_PAGE, NUM_PAGES + 1):
        start_index = (page - 1) * 10 + 1
        print(f"\n[+] Fetching results page {page} (start={start_index})...")

        try:
            items = google_search_via_requests(QUERY, API_KEY, CSE_ID, start_index, proxies=proxies)
        except requests.RequestException as e:
            print(f"[!] Network error on page {page}: {e}")
            break
        except Exception as e:
            print(f"[!] Error fetching page {page}: {e}")
            break

        if not items:
            print("[i] No items returned (end or blocked).")
            break

        new_count = 0
        for item in items:
            text = f"{item.get('title', '')} {item.get('snippet', '')} {item.get('htmlTitle','')}"
            emails = extract_emails(text)
            for email in emails:
                if email not in found_emails:
                    found_emails.add(email)
                    new_count += 1
                    print(f"  ✓ {email}")
                    save_emails(OUTPUT_FILE, found_emails)

        print(f"[✓] Page {page} done. {new_count} new emails this page. Total: {len(found_emails)}")

    print(f"\n[✓] Finished. {len(found_emails)} unique emails saved to {OUTPUT_FILE}")


if __name__ == "__main__":
    main()

