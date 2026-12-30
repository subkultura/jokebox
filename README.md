# 🎵 Jokebox

A web-browser jukebox with a touchscreen kiosk. Built with FastAPI and a touch-optimized frontend; the kiosk browser plays the audio.

## Features

- 🎵 **Local Music Library** - Scan and play your local music collection
- 📺 **YouTube Integration** - Search and play YouTube videos
- ⏳ **Track Cooldown** - Configurable wait between added tracks
- 🖐️ **Touch Optimized** - Designed for touchscreen kiosks
- 🎨 **Beautiful UI** - Dark theme with album art support
- 📱 **Responsive** - Works on any screen size
- 🔧 **Admin Panel** - Web-based administration

## Quick Start

### Prerequisites

- Python 3.13+ on the server (Linux, macOS or modern Windows)
- A kiosk browser on the same machine that plays the audio (e.g. Chromium)

### Installation

1. Clone or download this repository
2. Create a virtual environment and install dependencies:
   ```bash
   uv sync
   ```

4. Copy the example environment file:
   ```bash
   cp .env.example .env
   ```

5. Start the server:
   ```bash
   # Linux/Mac (with optional kiosk browser)
   ./start.sh

   # Windows
   start.bat

   # Or manually
   python -m uvicorn backend.app.main:app --host 0.0.0.0 --port 8000
   ```

6. Open the kiosk at `http://localhost:8000/`. The page outputs the audio itself.

## Configuration

Edit `.env` file to customize:

| Setting | Description | Default |
|---------|-------------|---------|
| `MUSIC_DIR` | Path to your music files | `./music` |
| `TRACK_COOLDOWN` | Seconds before another track can be added (`0` disables) | `60` |
| `PLAYER_CONTROLS` | Let visitors pause/resume | `true` |
| `YOUTUBE_ENABLED` | Enable YouTube search | `true` |
| `ADMIN_PASSWORD` | Admin panel password | `admin` |
| `KIOSK_MODE` | Enable kiosk restrictions | `true` |
| `IDLE_TIMEOUT` | Seconds before returning home | `300` |

## Adding Music

1. Copy your music files to the `music/` directory
2. Supported formats: MP3, FLAC, OGG, M4A, WAV
3. The scanner will automatically extract metadata and cover art
4. Trigger a scan from the admin panel or restart the server

## Offline Use

Run the backend and the kiosk browser on the same machine; it needs no internet connection.
Local music always plays. The YouTube tile only shows while the machine can reach youtube.com (checked every 30 seconds).

## Raspberry Pi Setup

### Hardware

- Raspberry Pi 3/4/5
- Touchscreen display
- Audio HAT or USB sound card

### Software Setup

```bash
# Update system
sudo apt update && sudo apt upgrade -y

# Install required packages
sudo apt install -y python3-pip python3-venv

# Enable SPI/I2C if needed for audio HAT
# (Follow your HAT manufacturer's instructions)

# Create service for auto-start
sudo tee /etc/systemd/system/jokebox.service > /dev/null <<EOF
[Unit]
Description=Jokebox Music Player
After=network.target

[Service]
Type=simple
User=pi
WorkingDirectory=/home/pi/jokebox
Environment=PATH=/home/pi/jokebox/.venv/bin
ExecStart=/home/pi/jokebox/.venv/bin/uvicorn backend.app.main:app --host 0.0.0.0 --port 8000
Restart=always

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl enable jokebox
sudo systemctl start jokebox
```

### Kiosk Mode

For a full kiosk experience on Raspberry Pi:

```bash
# Install unclutter to hide cursor
sudo apt install -y unclutter

# Edit autostart
mkdir -p ~/.config/lxsession/LXDE-pi
cat > ~/.config/lxsession/LXDE-pi/autostart <<EOF
@lxpanel --profile LXDE-pi
@pcmanfm --desktop --profile LXDE-pi
@xscreensaver -no-splash
@unclutter -idle 0.1 -root
@chromium-browser --kiosk --app=http://localhost:8000/ --autoplay-policy=no-user-gesture-required --no-first-run --no-default-browser-check --disable-infobars
EOF
```

## API Endpoints

### Library
- `GET /library/artists` - List artists
- `GET /library/albums` - List albums
- `GET /library/songs` - List songs
- `GET /library/genres` - List genres
- `POST /library/scan` - Trigger library scan

### Player
- `POST /player/play/{song_id}` - Play a song
- `POST /player/queue/{song_id}` - Add to queue
- `POST /player/pause` - Pause playback
- `POST /player/resume` - Resume playback
- `POST /player/stop` - Stop playback
- `GET /player/status` - Get player status

### YouTube
- `POST /youtube/search` - Search YouTube
- `POST /youtube/play/{video_id}` - Play YouTube video

- `GET /player/stream/local/{song_id}` - Audio file for the kiosk
- `GET /player/stream/youtube/{video_id}` - Redirect to the YouTube audio stream
- `POST /player/ended/{track_token}` - Kiosk reports the track finished

### Admin
- `GET /admin/stats` - Get statistics
- `POST /admin/scan` - Trigger library scan
- `POST /admin/volume` - Set volume
- `POST /admin/cooldown` - Set track cooldown
- `POST /admin/controls` - Enable/disable visitor pause/resume
- `POST /admin/next` - Skip to the next queued song
- `POST /admin/shutdown` - Shutdown system

## Project Structure

```
jokebox/
├── backend/
│   └── app/
│       ├── api/           # API routes
│       ├── core/          # Config, database
│       ├── models/        # Database models
│       └── services/      # Business logic
├── frontend/              # Static files
│   ├── css/
│   ├── js/
│   └── assets/
├── music/                 # Music files
├── start.sh               # Linux startup
├── start.bat              # Windows startup
├── pyproject.toml         # Python deps
└── .env                   # Configuration
```

## Troubleshooting

### No sound on Raspberry Pi
```bash
# Check audio output
amixer scontrols
# Set output to headphone jack
amixer cset numid=3 1
# Or to HDMI
amixer cset numid=3 2
```

### No sound on the kiosk
Make sure the browser was started with `--autoplay-policy=no-user-gesture-required` (or tap the screen once).

## License

MIT License, see [LICENSE](LICENSE). The bundled Now font is under the SIL Open Font License, see [frontend/fonts/OFL.txt](frontend/fonts/OFL.txt).

## Credits

Built with:
- [FastAPI](https://fastapi.tiangolo.com/)
- [yt-dlp](https://github.com/yt-dlp/yt-dlp)
- [SQLAlchemy](https://www.sqlalchemy.org/)
