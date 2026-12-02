"""Real browser + Vite + Django live server on an isolated pytest database."""
import os
from pathlib import Path
import re
import socket
import subprocess
import time
from urllib.request import urlopen

import pytest
from selenium import webdriver
from selenium.common.exceptions import WebDriverException
from selenium.webdriver.chrome.service import Service


@pytest.fixture(scope="session")
def frontend_server():
    frontend = Path(__file__).resolve().parents[2] / "frontend"
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    return frontend, port, url, dict(os.environ)


@pytest.fixture
def app_url(frontend_server, live_server, settings, tmp_path):
    frontend, port, url, env = frontend_server
    settings.ARTICLE_PDF_ROOT = tmp_path / "pdfs"
    settings.ARTICLE_PDF_STORAGE_BACKEND = "local"
    # Direct browser requests exercise actual cross-origin CORS headers.
    settings.CORS_ALLOWED_ORIGINS = [url]
    env = dict(env, VITE_API_URL=f"{live_server.url}/api/v1")
    log = (tmp_path / "vite.log").open("w", encoding="utf-8")
    process = subprocess.Popen(
        ["node", str(frontend / "node_modules/vite/bin/vite.js"),
         "--host", "127.0.0.1", "--port", str(port), "--strictPort"],
        cwd=frontend, env=env, stdout=log, stderr=subprocess.STDOUT,
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
    )
    try:
        deadline = time.monotonic() + 45
        while time.monotonic() < deadline:
            if process.poll() is not None:
                raise RuntimeError((tmp_path / "vite.log").read_text(encoding="utf-8"))
            try:
                with urlopen(url, timeout=1):
                    break
            except OSError:
                time.sleep(0.2)
        else:
            raise RuntimeError("Vite did not become ready within 45 seconds")
        yield url
    finally:
        process.terminate()
        process.wait(timeout=15)
        log.close()


@pytest.fixture
def browser(app_url):
    options = webdriver.ChromeOptions()
    options.add_argument("--headless=new")
    options.add_argument("--window-size=1440,1200")
    options.set_capability("goog:loggingPrefs", {"browser": "ALL"})
    service = Service(executable_path=os.environ["CHROMEDRIVER"]) if os.environ.get("CHROMEDRIVER") else Service()
    driver = webdriver.Chrome(options=options, service=service)
    driver.set_page_load_timeout(30)
    yield driver
    driver.quit()


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    driver = item.funcargs.get("browser")
    if driver is not None and report.when == "call":
        import pytest_html

        extras = getattr(report, "extras", [])
        try:
            png = driver.get_screenshot_as_base64()
        except WebDriverException as error:
            # Preserve the actual test failure if Chrome crashes or is killed.
            extras.append(pytest_html.extras.text(str(error), name="Captura no disponible"))
            report.extras = extras
            return
        extras.append(pytest_html.extras.png(png, name="Evidencia Informe 2"))
        report.extras = extras
        evidence = Path(item.config.rootpath) / "qa-results" / "hu13"
        evidence.mkdir(parents=True, exist_ok=True)
        name = re.sub(r"[^a-zA-Z0-9_-]", "_", item.name)
        driver.save_screenshot(str(evidence / f"{name}.png"))
