# YT Music → Monochrome Playlist Sync

Scrapes a YouTube Music playlist and adds all tracks to a Monochrome.tf playlist automatically.

## Requirements

- Python 3.8+
- Google Chrome installed

## Setup

### 1. Clone the repo
```bash
git clone https://github.com/yourusername/yt-to-monochrom.git
cd yt-to-monochrom
```

### 2. Create and activate a virtual environment

**Windows:**
```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

**macOS/Linux:**
```bash
python3 -m venv venv
source venv/bin/activate
```

To deactivate the venv when done:
```bash
deactivate
```

### 3. Install dependencies
```bash
pip install playwright
playwright install chromium
```

### 4. Create a Chrome profile for Monochrome

**Windows:**
```powershell
& "C:\Program Files\Google\Chrome\Application\chrome.exe" --user-data-dir=".\chrome-profile"
```

**macOS:**
```bash
"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --user-data-dir="./chrome-profile"
```

**Linux:**
```bash
google-chrome --user-data-dir="./chrome-profile"
```

Log in to monochrome.tf in the browser window that opens, then close it completely.

### 5. Edit the config at the top of `main.py`
```python
YTMUSIC_PLAYLIST_URL = "https://music.youtube.com/playlist?list=..."
TARGET_PLAYLIST_NAME  = "My Playlist"
CHROME_PROFILE_PATH   = r".\chrome-profile"        # Windows
# CHROME_PROFILE_PATH = "./chrome-profile"          # macOS / Linux
```

### 6. Run
```bash
python main.py
```

## Usage

1. The script opens Chrome with your Monochrome profile
2. Press ENTER once you confirm you're logged in
3. A second tab opens YouTube Music — scroll to load all tracks, then press ENTER
4. The script searches and adds each track automatically

## Output

| File | Description |
|------|-------------|
| `tracks.txt` | List of all scraped tracks |
| `logs/run_YYYY-MM-DD_HH-MM-SS.log` | Detailed log of each run |

## Notes

- The script always prefers HD versions over Atmos or plain versions
- Remix, live, karaoke, and instrumental versions are skipped unless no original exists
- Already-added tracks are detected and skipped automatically
- Failed tracks are listed at the end of each run and in the log file
