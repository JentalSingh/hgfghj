#!/usr/bin/env python
# coding: utf-8

"""
Clayton County GA – Upload PDF → Get File URL (Final, Fully Improved)
URL: https://appeals.claytoncountyga.gov/
PDF: c2281af181eaa959a7ee2d0db27dffec.pdf
"""

from playwright.sync_api import sync_playwright
import time
import random
import requests
import tempfile
import logging
from pathlib import Path

# ============================================================
# CONFIGURATION
# ============================================================
BASE_DIR = Path(__file__).resolve().parent
TARGET_URL = "https://appeals.claytoncountyga.gov/"
PDF_NAME = "c2281af181eaa959a7ee2d0db27dffec.pdf"
PDF_PATH = BASE_DIR / "input_pdfs" / PDF_NAME
PROXY_FILE = BASE_DIR / "proxies.txt"          # optional

# If Formidable changes folder structure, update this range.
FORMIDABLE_FOLDER_RANGE = range(1, 11)         # folders 1 through 10

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ============================================================
# MAIN CLASS
# ============================================================
class ClaytonBot:
    def __init__(self):
        self.proxies_list = self._load_proxies()
        self.useragents = "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:109.0) Gecko/20100101 Firefox/115.0"
        self.proxy_string = None
        self.proxy_used = None
        self.host = None
        self.port = None
        self.proxy_user = None
        self.proxy_password = None
        self.firefox = None
        self.page = None
        self.playwright = None
        self.use_direct = False

    def _load_proxies(self):
        proxies = []
        if PROXY_FILE.exists():
            with open(PROXY_FILE, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith("#"):
                        proxies.append(line)
            print(f"✅ Loaded {len(proxies)} proxies")
        else:
            print("ℹ️ No proxy file – using direct connection.")
        return proxies

    def _parse_proxy(self, proxy_str):
        proxy_str = proxy_str.replace('http://', '').replace('https://', '')
        parts = proxy_str.split(':')
        if len(parts) == 4:
            host, port, user, pwd = parts
            return host, port, user, pwd
        elif len(parts) == 2:
            host, port = parts
            return host, port, None, None
        return None, None, None, None

    def _proxy_works(self, host, port, user=None, pwd=None, timeout=10):
        try:
            proxy_url = f"http://{host}:{port}"
            proxies = {"http": proxy_url, "https": proxy_url}
            if user and pwd:
                proxy_url = f"http://{user}:{pwd}@{host}:{port}"
                proxies = {"http": proxy_url, "https": proxy_url}
            r = requests.get("https://httpbin.org/ip", proxies=proxies, timeout=timeout)
            return r.status_code == 200
        except Exception:
            return False

    def _pick_working_proxy(self):
        if not self.proxies_list:
            return None, None
        random.shuffle(self.proxies_list)
        for proxy_str in self.proxies_list:
            host, port, user, pwd = self._parse_proxy(proxy_str)
            if host and port and self._proxy_works(host, port, user, pwd):
                self.host = host
                self.port = port
                self.proxy_user = user
                self.proxy_password = pwd
                self.proxy_string = proxy_str
                print(f"✅ Working proxy: {host}:{port}")
                return self.proxy_string, True
        print("❌ No working proxy found – will use direct connection.")
        self.use_direct = True
        return None, False

    def config(self):
        logger.critical("Start---")
        self.playwright = sync_playwright().start()

        max_attempts = 3 if self.proxies_list else 1
        last_error = None

        for attempt in range(1, max_attempts + 1):
            temp_dir = tempfile.mkdtemp()
            try:
                if self.proxies_list and not self.use_direct:
                    self.proxy_string, self.proxy_used = self._pick_working_proxy()

                proxy_config = None
                if self.proxy_string and not self.use_direct:
                    proxy_config = {
                        "server": f"http://{self.host}:{self.port}",
                        "username": self.proxy_user,
                        "password": self.proxy_password,
                    }

                self.firefox = self.playwright.firefox.launch_persistent_context(
                    temp_dir,
                    headless=False,
                    proxy=proxy_config,
                    viewport={"width": 600, "height": 700},
                    device_scale_factor=1,
                    is_mobile=False,
                    has_touch=False,
                    locale="en-US",
                    extra_http_headers={"Accept-Language": "en-US,en;q=0.9"},
                    user_agent=self.useragents,
                )
                self.firefox.add_init_script(
                    """
                    Object.defineProperty(navigator, 'language', {get: () => 'en-US'});
                    Object.defineProperty(navigator, 'languages', {get: () => ['en-US', 'en']});
                    """
                )

                self.page = self.firefox.pages[0]
                self.page.goto(TARGET_URL, wait_until="domcontentloaded", timeout=90000)
                self.page.wait_for_load_state("networkidle", timeout=30000)
                print("✅ Page loaded")
                return

            except Exception as e:
                last_error = e
                print(f"❌ Browser launch attempt {attempt} failed: {e}")
                if self.firefox:
                    self.firefox.close()
                    self.firefox = None
                if attempt == max_attempts and not self.use_direct:
                    print("🔄 Falling back to direct connection...")
                    self.use_direct = True
                    self.proxy_string = None
                    continue
                continue

        raise Exception(f"All browser launch attempts failed: {last_error}")

    # ================================================================
    # UPLOAD AND GET URL
    # ================================================================
    def _upload_and_get_url(self, pdf_path):
        print("\n📤 Uploading PDF...")

        # Find the file input (no styling needed)
        file_input = None
        selectors = [
            "input[type='file'][accept*='.pdf']",
            "input[type='file']",
            ".wpforms-file-upload input",
            "input[name*='file']",
        ]
        for selector in selectors:
            elem = self.page.locator(selector).first
            if elem.count() > 0 and elem.is_enabled():
                file_input = elem
                print(f"✅ Found file input: {selector}")
                break

        if not file_input:
            all_inputs = self.page.locator("input[type='file']").all()
            if all_inputs:
                file_input = all_inputs[0]
                print("✅ Found file input via fallback")
            else:
                raise Exception("No file input found on the page")

        # Attach file and wait for the upload AJAX request
        print(f"📎 Uploading: {pdf_path.name}")
        with self.page.expect_response(
            lambda r: "admin-ajax.php" in r.url and r.request.method == "POST",
            timeout=15000
        ) as upload_response:
            file_input.set_input_files(str(pdf_path))

        # Capture and log the upload response
        response = upload_response.value
        print(f"📡 Upload response status: {response.status}")
        try:
            body = response.text()
            print(f"📡 Upload response body: {body[:200]}")
        except Exception as e:
            print(f"⚠️ Could not read response body: {e}")

        # Wait for Dropzone to show the filename
        try:
            self.page.wait_for_selector(".dz-preview.dz-success span[data-dz-name]", timeout=30000)
        except Exception as e:
            print(f"❌ Dropzone preview not found: {e}")
            return None

        # Extract the filename from the most recent successful upload
        filename = (
            self.page
            .locator(".dz-preview.dz-success span[data-dz-name]")
            .last
            .text_content()
            .strip()
        )

        if not filename:
            raise RuntimeError("Dropzone filename is empty – upload may have failed.")

        print(f"✅ Uploaded filename: {filename}")

        # Search for the actual file URL in the Formidable uploads folder
        print("🔍 Searching for the uploaded file URL...")
        for folder in FORMIDABLE_FOLDER_RANGE:
            test_url = (
                f"https://appeals.claytoncountyga.gov/"
                f"wp-content/uploads/formidable/{folder}/{filename}"
            )
            try:
                resp = self.page.request.get(test_url, timeout=5000)
                content_type = resp.headers.get("content-type", "").lower()
                if resp.status == 200 and "application/pdf" in content_type:
                    print(f"✅ URL found in folder {folder}")
                    return test_url
                # If it's 200 but not PDF, log that but continue
                if resp.status == 200:
                    print(f"⚠️ Folder {folder} returned 200 but not PDF: {content_type}")
            except Exception as e:
                print(f"⚠️ Folder {folder} check failed: {e}")
                continue

        print("❌ Could not locate the uploaded file URL")
        return None

    # -----------------------------------------------------------------
    # MAIN RUNNER
    # -----------------------------------------------------------------
    def run(self):
        try:
            self.config()
            pdf_url = self._upload_and_get_url(PDF_PATH)

            # Screenshot (optional)
            try:
                self.page.screenshot(path=str(BASE_DIR / "clayton_result.png"))
                print("📸 Screenshot saved")
            except Exception:
                pass

            if pdf_url:
                pdf_url = pdf_url.replace('\\/', '/')
                print("\n" + "="*70)
                print("✅ SUCCESS!")
                print(f"🔗 PDF URL: {pdf_url}")
                with open(BASE_DIR / "clayton_url.txt", "w") as f:
                    f.write(pdf_url)
                print("="*70)
            else:
                print("\n⚠️ URL not captured")
                with open(BASE_DIR / "clayton_debug.html", "w", encoding="utf-8") as f:
                    f.write(self.page.content())
                print("📄 Debug HTML saved")

        except Exception as e:
            print(f"❌ Error: {e}")
            import traceback
            traceback.print_exc()
            try:
                if self.page:
                    self.page.screenshot(path=str(BASE_DIR / "clayton_error.png"))
            except Exception:
                pass
        finally:
            try:
                if self.firefox:
                    self.firefox.close()
                    print("✅ Firefox closed")
            except Exception:
                pass
            try:
                if self.playwright:
                    self.playwright.stop()
                    print("✅ Playwright stopped")
            except Exception:
                pass

if __name__ == "__main__":
    bot = ClaytonBot()
    bot.run()