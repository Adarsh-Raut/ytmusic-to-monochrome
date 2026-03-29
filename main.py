from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError
import time
import logging
from datetime import datetime
import os

YTMUSIC_PLAYLIST_URL = "YOUR_PLAYLIST_URL"
MONOCHROM_URL = "https://monochrome.tf"
TARGET_PLAYLIST_NAME = "YOUR_PLAYLIST_NAME"
CHROME_PROFILE_PATH = r"YOUR_CHROME_PROFILE_PATH"
# Example: r"C:\Users\YourName\Projects\yt-to-monochrom\chrome-profile"


# ─── Logging Info ────────────────────────────────────────────────────────────


def setup_logger():
    """Set up a logger that writes to both console and a dated log file."""
    log_dir = "logs"
    os.makedirs(log_dir, exist_ok=True)

    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    log_file = os.path.join(log_dir, f"run_{timestamp}.log")

    logger = logging.getLogger("monochrom")
    logger.setLevel(logging.DEBUG)

    # File handler — detailed logs
    fh = logging.FileHandler(log_file, encoding="utf-8")
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(
        logging.Formatter(
            "%(asctime)s  %(levelname)-8s  %(message)s", datefmt="%Y-%m-%d %H:%M:%S"
        )
    )

    # Console handler — same output as before
    ch = logging.StreamHandler()
    ch.setLevel(logging.DEBUG)
    ch.setFormatter(logging.Formatter("%(message)s"))

    logger.addHandler(fh)
    logger.addHandler(ch)

    logger.info(f"📁 Log file: {log_file}")
    return logger


# ─── YouTube Music ────────────────────────────────────────────────────────────


def scroll_until_loaded(page):
    last = 0
    while True:
        count = page.locator("ytmusic-responsive-list-item-renderer").count()
        print(f"  Loaded: {count} tracks")
        if count == last:
            break
        last = count
        page.mouse.wheel(0, 5000)
        time.sleep(1.5)


def get_playlist_track_count(page):
    """Read the official track count from the playlist header."""
    try:
        second_subtitle = page.locator(
            "yt-formatted-string.second-subtitle"
        ).inner_text()
        print(f"  📋 Header text: {second_subtitle}")
        import re

        match = re.search(r"(\d+)\s+track", second_subtitle, re.IGNORECASE)
        if match:
            count = int(match.group(1))
            print(f"  📋 Playlist has {count} tracks (from header)")
            return count
    except:
        pass
    return None


def scrape_ytmusic(page):
    print("🎵 Opening YouTube Music playlist...")
    page.goto(YTMUSIC_PLAYLIST_URL)
    input("👉 Press ENTER once the page has fully loaded...")
    scroll_until_loaded(page)

    # Get official count from playlist header
    expected_count = get_playlist_track_count(page)

    tracks = []
    rows = page.locator("ytmusic-responsive-list-item-renderer")
    total = rows.count()

    for i in range(total):
        # Stop if we've hit the expected count
        if expected_count and len(tracks) >= expected_count:
            print(f"  ✋ Stopping at {expected_count} tracks (playlist limit)")
            break

        row = rows.nth(i)
        try:
            title_el = row.locator("yt-formatted-string.title a")
            artist_el = row.locator(".secondary-flex-columns yt-formatted-string")
            if title_el.count() == 0 or artist_el.count() == 0:
                continue
            title = title_el.inner_text().strip()
            artist = artist_el.first.inner_text().strip()
            if title and artist:
                tracks.append({"title": title, "artist": artist})
        except:
            continue

    print(f"✅ Scraped {len(tracks)} tracks\n")
    return tracks


def save_tracks_to_file(tracks, filepath="tracks.txt"):
    # Always overwrite, never append
    with open(filepath, "w", encoding="utf-8") as f:
        for i, track in enumerate(tracks, 1):
            f.write(f"{i}. {track['title']} — {track['artist']}\n")
    print(f"💾 Saved {len(tracks)} tracks to {filepath}\n")


# ─── Monochrome helpers ───────────────────────────────────────────────────────


def is_modal_open(page, modal_id):
    try:
        return page.evaluate(
            f"""
            (() => {{
                const el = document.getElementById('{modal_id}');
                if (!el) return false;
                return getComputedStyle(el).display !== 'none';
            }})()
        """
        )
    except:
        return False


def wait_for_modal(page, modal_id, timeout=5000):
    deadline = time.time() + timeout / 1000
    while time.time() < deadline:
        if is_modal_open(page, modal_id):
            return True
        time.sleep(0.1)
    return False


def close_all_modals(page):
    try:
        page.evaluate(
            """
            () => {
                const cm = document.getElementById('context-menu');
                if (cm) cm.style.visibility = 'hidden';
                ['playlist-select-modal', 'playlist-modal'].forEach(id => {
                    const el = document.getElementById(id);
                    if (el) el.style.display = 'none';
                });
            }
        """
        )
        time.sleep(0.2)
    except:
        pass
    try:
        page.keyboard.press("Escape")
        time.sleep(0.2)
    except:
        pass


def search_track(page, track):
    query = f"{track['title']} {track['artist']}"

    # Navigate directly to search URL instead of typing in the search box
    # This forces a clean page state every time
    encoded = query.replace(" ", "%20")
    page.goto(f"{MONOCHROM_URL}/search/{encoded}", wait_until="domcontentloaded")

    page.wait_for_selector(".track-item", timeout=8000)
    time.sleep(0.5)


def artist_matches(a_lower, artist_text):
    """
    Check if the search artist matches the result artist.
    Requires the artist to be a primary artist, not just featured.
    """
    artist_lower = artist_text.lower()

    # Exact match
    if a_lower == artist_lower:
        return True

    # Artist is the first listed (primary artist)
    # Split by common separators and check first artist
    import re

    primary = re.split(r"[,&•]", artist_lower)[0].strip()
    if a_lower == primary:
        return True

    # Artist name contains the search term as a whole word
    # Use word boundary to avoid "itzy" matching "itzy" inside longer strings
    # but NOT matching when it's buried in a collaboration list as non-primary
    if re.search(r"\b" + re.escape(a_lower) + r"\b", artist_lower):
        # Make sure it's actually the primary or solo artist
        # If there are multiple artists, only match if search artist is first
        artists = re.split(r"[,&]", artist_lower)
        if len(artists) > 1:
            # Multi-artist result — only match if search artist is first
            return artists[0].strip() == a_lower
        return True

    return False


def find_best_match(page, track):
    items = page.locator(".track-item")
    count = items.count()

    if count == 0:
        return None

    t_lower = track["title"].lower()
    a_lower = track["artist"].lower()

    non_original_keywords = [
        "remix",
        "live",
        "karaoke",
        "instrumental",
        "sped up",
        "slowed",
        "acoustic",
        "cover",
        "edit",
        "mix",
        "extended",
        "radio",
        "remaster",
        "orchestral",
        "demo",
    ]

    def is_non_original(title_text):
        tl = title_text.lower()
        for kw in non_original_keywords:
            if kw in tl and kw not in t_lower:
                return True
        return False

    hd_match = None
    plain_match = None
    atmos_match = None

    # First pass: original versions only, strict artist matching
    for i in range(min(count, 15)):
        item = items.nth(i)
        try:
            title_text = item.locator(".title").inner_text().strip()
            artist_text = item.locator(".artist").inner_text().strip()

            if t_lower not in title_text.lower():
                continue
            if not artist_matches(a_lower, artist_text):
                continue
            if is_non_original(title_text):
                continue

            has_hd = item.locator(".quality-hires").count() > 0
            has_atmos = item.locator(".quality-atmos").count() > 0

            if has_hd and hd_match is None:
                hd_match = item
            elif not has_hd and not has_atmos and plain_match is None:
                plain_match = item
            elif has_atmos and atmos_match is None:
                atmos_match = item

        except:
            continue

    if hd_match:
        print(f"  🎵 HD version")
        return hd_match
    if plain_match:
        print(f"  🎵 Plain version")
        return plain_match
    if atmos_match:
        print(f"  🎵 Atmos version (no HD available)")
        return atmos_match

    # Second pass: relax non-original filter but keep strict artist match
    print(f"  ⚠ No original version found, relaxing filter...")
    hd_match = plain_match = atmos_match = None

    for i in range(min(count, 15)):
        item = items.nth(i)
        try:
            title_text = item.locator(".title").inner_text().strip()
            artist_text = item.locator(".artist").inner_text().strip()

            if t_lower not in title_text.lower():
                continue
            if not artist_matches(a_lower, artist_text):
                continue

            has_hd = item.locator(".quality-hires").count() > 0
            has_atmos = item.locator(".quality-atmos").count() > 0

            if has_hd and hd_match is None:
                hd_match = item
            elif not has_hd and not has_atmos and plain_match is None:
                plain_match = item
            elif has_atmos and atmos_match is None:
                atmos_match = item
        except:
            continue

    if hd_match:
        print(f"  🎵 HD version (relaxed)")
        return hd_match
    if plain_match:
        print(f"  🎵 Plain version (relaxed)")
        return plain_match
    if atmos_match:
        print(f"  🎵 Atmos version (relaxed)")
        return atmos_match

    # Third pass: fall back to any title match, first result
    print(f"  ⚠ No artist match found, using first result")
    return items.first


def right_click_and_add_to_playlist(page, track_item):
    track_item.scroll_into_view_if_needed()
    time.sleep(0.5)

    try:
        track_item.click(button="right")
        time.sleep(0.8)

        visible = page.evaluate(
            """
            () => {
                const cm = document.getElementById('context-menu');
                return cm && cm.style.visibility === 'visible';
            }
        """
        )

        if not visible:
            raise Exception("menu not visible")

    except:
        box = track_item.bounding_box()
        if not box:
            print("  ❌ No bounding box")
            return False

        cx = box["x"] + box["width"] / 2
        cy = box["y"] + box["height"] / 2

        page.mouse.move(cx, cy)
        time.sleep(0.3)
        page.mouse.click(cx, cy, button="right")
        time.sleep(0.8)

        visible = page.evaluate(
            """
            () => {
                const cm = document.getElementById('context-menu');
                return cm && cm.style.visibility === 'visible';
            }
        """
        )

        if not visible:
            print("  ❌ Context menu didn't appear")
            return False

    # ── Click "Add to playlist" via JS to bypass dismiss listeners ──
    clicked = page.evaluate(
        """
        () => {
            const li = document.querySelector('#context-menu li[data-action="add-to-playlist"]');
            if (!li) return 'not found';
            if (getComputedStyle(li).display === 'none') return 'hidden';
            li.click();
            return 'clicked';
        }
    """
    )
    print(f"  📋 Add to playlist: {clicked}")

    if clicked != "clicked":
        print(f"  ❌ Could not click Add to playlist: {clicked}")
        return False

    if not wait_for_modal(page, "playlist-select-modal", timeout=5000):
        print("  ❌ Playlist selection modal didn't appear")
        return False

    return True


def select_playlist(page):
    time.sleep(0.3)

    options = page.locator("#playlist-select-list .modal-option[data-id]")
    count = options.count()

    for i in range(count):
        option = options.nth(i)
        try:
            label = option.locator("span").first.inner_text().strip()
            if label.lower() == TARGET_PLAYLIST_NAME.lower():
                classes = option.get_attribute("class") or ""
                if "already-contains" in classes:
                    print(f"  ⏭️  Already in playlist, skipping")
                    page.locator("#playlist-select-cancel").click()
                    time.sleep(0.3)
                    return True
                else:
                    option.click()
                    print(f"  ✅ Added to playlist '{TARGET_PLAYLIST_NAME}'")
                    time.sleep(0.4)
                    return True
        except:
            continue

    # Not found — create it
    print(f"  📝 Creating playlist '{TARGET_PLAYLIST_NAME}'...")
    page.locator(".create-new-option").click()

    try:
        page.wait_for_function(
            """() => {
                const el = document.getElementById('playlist-modal');
                return el && getComputedStyle(el).display !== 'none';
            }""",
            timeout=4000,
        )
    except PlaywrightTimeoutError:
        print("  ❌ Create playlist modal didn't appear")
        return False

    page.locator("#playlist-name-input").fill(TARGET_PLAYLIST_NAME)
    page.locator("#playlist-modal-save").click()

    try:
        page.wait_for_function(
            """() => {
                const el = document.getElementById('playlist-modal');
                return !el || getComputedStyle(el).display === 'none';
            }""",
            timeout=4000,
        )
    except:
        pass

    time.sleep(0.5)
    print(f"  📁 Created playlist '{TARGET_PLAYLIST_NAME}'")
    return True


def add_track_to_monochrom(page, track):
    print(f"  🔍 {track['title']} — {track['artist']}")

    close_all_modals(page)
    time.sleep(0.3)

    try:
        search_track(page, track)
    except PlaywrightTimeoutError:
        print("  ❌ Search timed out / no results")
        close_all_modals(page)
        return False

    item = find_best_match(page, track)
    if item is None:
        print("  ❌ No results found")
        return False

    if not right_click_and_add_to_playlist(page, item):
        close_all_modals(page)
        return False

    try:
        result = select_playlist(page)
    except Exception as e:
        print(f"  ❌ Playlist selection error: {e}")
        close_all_modals(page)
        return False

    close_all_modals(page)
    time.sleep(0.3)
    return result


# ─── Entry point ─────────────────────────────────────────────────────────────


def main():
    with sync_playwright() as p:
        browser = p.chromium.launch_persistent_context(
            user_data_dir=CHROME_PROFILE_PATH,
            channel="chrome",
            headless=False,
            args=[
                "--start-maximized",
                "--disable-blink-features=AutomationControlled",
            ],
            ignore_default_args=["--enable-automation"],
            no_viewport=True,
        )

        log = setup_logger()
        log.info("=" * 55)
        log.info(f"🚀 Run started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        log.info(f"🎯 Target playlist: {TARGET_PLAYLIST_NAME}")
        log.info("=" * 55)

        if browser.pages:
            mono_page = browser.pages[0]
        else:
            mono_page = browser.new_page()

        mono_page.goto(MONOCHROM_URL)
        input("👉 Make sure you're logged in to Monochrome, then press ENTER...")

        yt_page = browser.new_page()
        tracks = scrape_ytmusic(yt_page)
        save_tracks_to_file(tracks)
        yt_page.close()

        log.info(f"📋 Scraped {len(tracks)} tracks from YouTube Music")

        mono_page.bring_to_front()
        mono_page.reload(wait_until="domcontentloaded")
        time.sleep(1)

        success = 0
        failed = 0
        failed_tracks = []

        for i, track in enumerate(tracks):
            track_label = f"{track['title']} — {track['artist']}"
            log.info(f"\n🎧 [{i+1}/{len(tracks)}] {track_label}")

            try:
                # Capture print output by running with log
                log.info(f"  🔍 {track['title']} — {track['artist']}")

                close_all_modals(mono_page)
                time.sleep(0.3)

                try:
                    search_track(mono_page, track)
                except PlaywrightTimeoutError:
                    log.warning(f"  ❌ Search timed out / no results")
                    failed += 1
                    failed_tracks.append(track)
                    continue

                item = find_best_match(mono_page, track)
                if item is None:
                    log.warning(f"  ❌ No results found")
                    failed += 1
                    failed_tracks.append(track)
                    continue

                # Check quality
                try:
                    has_hd = item.locator(".quality-hires").count() > 0
                    has_atmos = item.locator(".quality-atmos").count() > 0
                    if has_hd:
                        quality = "HD"
                    elif has_atmos:
                        quality = "Atmos"
                    else:
                        quality = "Plain"
                    log.info(f"  🎵 Quality: {quality}")
                except:
                    quality = "Unknown"

                if not right_click_and_add_to_playlist(mono_page, item):
                    log.warning(f"  ❌ Could not open context menu / add to playlist")
                    close_all_modals(mono_page)
                    failed += 1
                    failed_tracks.append(track)
                    continue

                result = select_playlist(mono_page)

                if result:
                    success += 1
                    log.info(f"  ✅ SUCCESS — {track_label} [{quality}]")
                else:
                    failed += 1
                    failed_tracks.append(track)
                    log.warning(f"  ❌ FAILED  — {track_label}")

            except Exception as e:
                log.error(f"  ❌ ERROR: {track_label} | {e}")
                failed += 1
                failed_tracks.append(track)
                close_all_modals(mono_page)

            time.sleep(1.0)

        # ── Summary ──
        log.info(f"\n{'═' * 55}")
        log.info(f"🏁 Run finished: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        log.info(
            f"✅ Success: {success}  |  ❌ Failed: {failed}  |  Total: {len(tracks)}"
        )

        if failed_tracks:
            log.info(f"\n❌ Failed tracks:")
            for t in failed_tracks:
                log.info(f"   • {t['title']} — {t['artist']}")

        log.info("=" * 55)

        input("\nDone! Press ENTER to close...")
        browser.close()


if __name__ == "__main__":
    main()
