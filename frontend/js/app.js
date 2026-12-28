// Jokebox Frontend Application
const I18N = {
    en: {
        artists: 'Artists', albums: 'Albums', genres: 'Genres', songs: 'Songs', queue: 'Queue',
        searchArtists: 'Search artists...', searchAlbums: 'Search albums...',
        searchSongs: 'Search songs...', searchYouTube: 'Search YouTube...',
        back: 'Back', selectSong: 'Select a song', home: 'Home', nowPlaying: 'Now Playing',
        space: 'Space', search: 'Search', pickTrack: 'Time to pick a track',
        playing: 'Playing', addedToQueue: 'Added to queue',
        failedArtist: 'Failed to load artist', failedAlbum: 'Failed to load album',
        failedArtists: 'Failed to load artists', failedAlbums: 'Failed to load albums',
        failedGenres: 'Failed to load genres', failedSongs: 'Failed to load songs',
        failedYouTube: 'Failed to search YouTube', failedQueue: 'Failed to load queue',
        noArtists: 'No artists found', addMusic: 'Add music to the library',
        noAlbums: 'No albums found', noGenres: 'No genres found', noSongs: 'No songs found',
        noResults: 'No results found', queueEmpty: 'Queue is empty', addFromLibrary: 'Add songs from the library',
        unknown: 'Unknown', unknownArtist: 'Unknown Artist', unknownYear: 'Unknown year',
        addToQueue: 'Add to queue', remove: 'Remove', cancel: 'Cancel', removeAsk: 'Remove from queue',
        nSongs: { one: 'song', other: 'songs' }, nAlbums: { one: 'album', other: 'albums' }
    },
    lt: {
        artists: 'Atlikėjai', albums: 'Albumai', genres: 'Žanrai', songs: 'Dainos', queue: 'Eilė',
        searchArtists: 'Ieškoti atlikėjų...', searchAlbums: 'Ieškoti albumų...',
        searchSongs: 'Ieškoti dainų...', searchYouTube: 'Ieškoti YouTube...',
        back: 'Atgal', selectSong: 'Pasirinkite dainą', home: 'Pradžia', nowPlaying: 'Dabar groja',
        space: 'Tarpas', search: 'Ieškoti', pickTrack: 'Laikas rinktis dainą',
        playing: 'Groja', addedToQueue: 'Pridėta į eilę',
        failedArtist: 'Nepavyko įkelti atlikėjo', failedAlbum: 'Nepavyko įkelti albumo',
        failedArtists: 'Nepavyko įkelti atlikėjų', failedAlbums: 'Nepavyko įkelti albumų',
        failedGenres: 'Nepavyko įkelti žanrų', failedSongs: 'Nepavyko įkelti dainų',
        failedYouTube: 'Nepavyko ieškoti YouTube', failedQueue: 'Nepavyko įkelti eilės',
        noArtists: 'Atlikėjų nerasta', addMusic: 'Įkelkite muzikos į biblioteką',
        noAlbums: 'Albumų nerasta', noGenres: 'Žanrų nerasta', noSongs: 'Dainų nerasta',
        noResults: 'Nieko nerasta', queueEmpty: 'Eilė tuščia', addFromLibrary: 'Pridėkite dainų iš bibliotekos',
        unknown: 'Nežinoma', unknownArtist: 'Nežinomas atlikėjas', unknownYear: 'Metai nežinomi',
        addToQueue: 'Į eilę', remove: 'Pašalinti', cancel: 'Atšaukti', removeAsk: 'Pašalinti iš eilės',
        nSongs: { one: 'daina', few: 'dainos', other: 'dainų' }, nAlbums: { one: 'albumas', few: 'albumai', other: 'albumų' }
    }
};

class JokeboxApp {
    constructor() {
        this.apiBase = '';
        this.currentScreen = 'home';
        this.screenHistory = [];
        this.playerState = {
            is_playing: false,
            current_song: null,
            volume: 80,
            queue_length: 0,
            duration: 0,
            track_token: null,
            stream_url: null,
            cooldown_remaining: 0,
            youtube_available: false
        };
        this.idleTimer = null;
        this.idleTimeout = 300000; // 5 minutes
        this.updateInterval = null;
        this.genres = [];
        this.youtubeResults = [];
        this.lang = I18N[localStorage.getItem('jokebox-lang')] ? localStorage.getItem('jokebox-lang') : 'en';

        // The jukebox screen itself outputs the audio. Local files get their own element so the
        // visualizer can analyse it; YouTube has no CORS headers, so routing it would mute it.
        this.localAudio = new Audio();
        this.ytAudio = new Audio();
        this.audio = this.localAudio;
        this.loadedToken = null;
        [this.localAudio, this.ytAudio].forEach(el => {
            el.addEventListener('ended', () => el === this.audio && this.reportEnded());
            el.addEventListener('error', () => el === this.audio && this.reportEnded());
        });

        this.init();
    }

    init() {
        this.setLanguage(this.lang);
        this.setupEventListeners();
        this.startStatusUpdates();
        this.scheduleGlitch();
        this.resetIdleTimer();
        this.startVisualizer();
    }

    // Visualizer: blobs drift, and on local tracks swell with the bass
    startVisualizer() {
        const blobs = [...document.querySelectorAll('.viz i')];
        const ctx = new AudioContext();
        const hook = () => {
            // Route only once the context runs: a suspended context would silence the element
            if (ctx.state !== 'running' || this.analyser) return;
            const source = ctx.createMediaElementSource(this.localAudio);
            this.analyser = ctx.createAnalyser();
            this.analyser.fftSize = 256;
            source.connect(this.analyser);
            this.analyser.connect(ctx.destination);
        };
        ctx.onstatechange = hook;
        ctx.resume().catch(() => {});
        document.addEventListener('pointerdown', () => ctx.resume().catch(() => {}));
        hook();

        const bins = new Uint8Array(128);
        let level = 0, avg = 1;
        const frame = (t) => {
            requestAnimationFrame(frame);
            if (this.currentScreen !== 'now-playing') return;
            let bass = 0;
            if (this.analyser && this.audio === this.localAudio && !this.audio.paused) {
                this.analyser.getByteFrequencyData(bins);
                bass = (bins[1] + bins[2] + bins[3] + bins[4]) / 4;
            }
            avg += (bass - avg) * 0.02;
            const hit = Math.min(1, Math.max(0, bass / (avg + 1) - 1));  // above-average bass = beat
            level = Math.max(hit, level * 0.9);
            blobs.forEach((b, i) => {
                const s = t / 1000 * (0.1 + i * 0.03);
                b.style.transform = `translate(${Math.sin(s + i * 2) * 30}vmin, ${Math.cos(s * 1.3 + i) * 20}vmin) scale(${1 + level * (0.6 + i * 0.15)})`;
            });
        };
        requestAnimationFrame(frame);
    }

    setupEventListeners() {
        // Touch events for idle timer
        document.addEventListener('touchstart', () => this.resetIdleTimer());
        document.addEventListener('click', () => this.resetIdleTimer());
        document.addEventListener('keydown', () => this.resetIdleTimer());

        // Prevent zoom on double tap
        let lastTouchEnd = 0;
        document.addEventListener('touchend', (e) => {
            const now = Date.now();
            if (now - lastTouchEnd <= 300) {
                e.preventDefault();
            }
            lastTouchEnd = now;
        }, { passive: false });

        // Prevent context menu
        document.addEventListener('contextmenu', (e) => e.preventDefault());

        // Keyboard shortcuts
        document.addEventListener('keydown', (e) => {
            // Ignore shortcuts when typing in an input
            if (e.target.tagName === 'INPUT' || e.target.tagName === 'TEXTAREA') {
                return;
            }

            if (e.key === ' ' || e.key === 'k') {
                e.preventDefault();
                this.togglePlay();
            } else if (e.key === 'Escape') {
                this.goBack();
            }
        });
    }

    resetIdleTimer() {
        if (this.idleTimer) {
            clearTimeout(this.idleTimer);
        }
        this.idleTimer = setTimeout(() => {
            this.goHome();
        }, this.idleTimeout);
    }

    // Navigation
    showScreen(screenId) {
        // Hide all screens
        document.querySelectorAll('.screen').forEach(screen => {
            screen.classList.remove('active');
        });

        // Show target screen
        const target = document.getElementById(`screen-${screenId}`);
        if (target) {
            target.classList.add('active');
        }

        // Update navigation
        document.querySelectorAll('.nav-btn').forEach(btn => btn.classList.remove('active'));

        // Update back button
        const backBtn = document.getElementById('btn-back');
        if (this.screenHistory.length > 0 && screenId !== 'home') {
            backBtn.style.display = 'flex';
        } else {
            backBtn.style.display = 'none';
        }

        this.currentScreen = screenId;
        window.scrollTo(0, 0);
        this.glitch();
    }

    navigateTo(screenId, data = null) {
        if (this.currentScreen !== 'home') {
            this.screenHistory.push({ screen: this.currentScreen, data: this.currentData });
        }
        this.currentData = data;
        this.showScreen(screenId);
    }

    goBack() {
        if (this.screenHistory.length > 0) {
            const previous = this.screenHistory.pop();
            this.currentData = previous.data;
            this.showScreen(previous.screen);
        } else {
            this.goHome();
        }
    }

    goHome() {
        this.closeConfirm();
        this.screenHistory = [];
        this.currentData = null;
        this.showScreen('home');
        document.querySelectorAll('.nav-btn').forEach(btn => btn.classList.remove('active'));
        document.querySelector('.nav-btn').classList.add('active');
    }

    // API Calls
    async apiCall(endpoint, options = {}) {
        try {
            const response = await fetch(`${this.apiBase}${endpoint}`, {
                headers: {
                    'Content-Type': 'application/json',
                },
                ...options
            });

            if (!response.ok) {
                if (response.status === 429) {
                    const body = await response.json();
                    throw new Error(body.detail);
                }
                throw new Error(`HTTP ${response.status}`);
            }

            return await response.json();
        } catch (error) {
            console.error('API Error:', error);
            this.showToast(error.message, 'error');
            throw error;
        }
    }

    // Status Updates
    startStatusUpdates() {
        this.updateStatus();
        this.updateInterval = setInterval(() => this.updateStatus(), 1000);
    }

    async updateStatus() {
        try {
            const status = await this.apiCall('/player/status');
            this.playerState = { ...this.playerState, ...status };
            this.syncAudio();
            this.updatePlayerUI();
            this.updateCooldownDisplay();
            this.updateYouTubeAvailability();
        } catch (error) {
            // Silently fail on status updates
        }
    }

    // Kiosk audio output: follow the server's current track, play state and volume
    syncAudio() {
        const { track_token, stream_url, is_playing, volume } = this.playerState;

        [this.localAudio, this.ytAudio].forEach(el => { el.volume = volume / 100; });

        if (track_token !== this.loadedToken) {
            this.loadedToken = track_token;
            const next = stream_url && stream_url.startsWith('/player/stream/youtube') ? this.ytAudio : this.localAudio;
            if (next !== this.audio) {
                this.audio.pause();
                this.audio.removeAttribute('src');
                this.audio.load();
                this.audio = next;
            }
            if (stream_url) {
                this.audio.src = stream_url;
            } else {
                this.audio.removeAttribute('src');
                this.audio.load();
            }
        }

        if (!stream_url) return;
        if (is_playing && this.audio.paused) {
            this.audio.play().catch(() => {});
        } else if (!is_playing && !this.audio.paused) {
            this.audio.pause();
        }
    }

    async reportEnded() {
        if (this.loadedToken === null || !this.audio.getAttribute('src')) return;
        try {
            await this.apiCall(`/player/ended/${this.loadedToken}`, { method: 'POST' });
        } catch (error) {
            // Next status poll retries via the same token
        }
        await this.updateStatus();
    }

    updatePlayerUI() {
        const { is_playing: isPlaying, current_song: currentSong, queue_length: queueLength } = this.playerState;
        const progress = this.audio.currentTime;
        const duration = this.playerState.duration || this.audio.duration || 0;

        // Update play button (hidden when admin turned visitor controls off)
        document.getElementById('play-btn').style.display = this.playerState.controls_enabled === false ? 'none' : '';
        const playIcon = document.getElementById('play-icon');
        const pauseIcon = document.getElementById('pause-icon');
        if (playIcon && pauseIcon) {
            playIcon.style.display = isPlaying ? 'none' : 'block';
            pauseIcon.style.display = isPlaying ? 'block' : 'none';
        }

        // Update track info
        const titleEl = document.getElementById('now-playing-title');
        const artistEl = document.getElementById('now-playing-artist');
        if (titleEl && currentSong) {
            titleEl.textContent = currentSong.title || this.t('unknown');
        }
        if (artistEl && currentSong) {
            artistEl.textContent = currentSong.artist_name || currentSong.artist || '-';
        }

        // Update progress
        const progressFill = document.getElementById('progress-fill');
        const currentTimeEl = document.getElementById('current-time');
        const totalTimeEl = document.getElementById('total-time');

        if (progressFill && duration > 0) {
            const percent = (progress / duration) * 100;
            progressFill.style.width = `${percent}%`;
        }

        if (currentTimeEl) {
            currentTimeEl.textContent = this.formatTime(progress || 0);
        }
        if (totalTimeEl) {
            totalTimeEl.textContent = this.formatTime(duration || 0);
        }

        // Update queue badge
        const queueBadge = document.getElementById('queue-badge');
        if (queueBadge) {
            queueBadge.textContent = queueLength;
            queueBadge.style.display = queueLength > 0 ? 'block' : 'none';
        }

        // Update album art
        const albumArt = document.getElementById('now-playing-art');
        if (albumArt && currentSong) {
            albumArt.innerHTML = this.cover(currentSong.album?.cover_art || currentSong.cover_art, currentSong.artist_name || currentSong.artist || currentSong.title, false);
        }
    }

    // Offline kiosk: only offer YouTube while the server can reach it
    updateYouTubeAvailability() {
        const available = this.playerState.youtube_available;
        document.getElementById('tile-youtube').style.display = available ? '' : 'none';
        if (!available && this.currentScreen === 'youtube') {
            this.hideKeyboard();
            this.goHome();
        }
    }

    updateCooldownDisplay() {
        const display = document.getElementById('cooldown-display');
        const remaining = this.playerState.cooldown_remaining;
        if (display) {
            display.textContent = remaining > 0 ? `⏳ ${remaining}s` : this.t('pickTrack');
        }
    }

    // Player Controls
    async playSong(songId) {
        if (this.playerState.current_song) return this.queueSong(songId);  // the server queues it anyway
        try {
            const result = await this.apiCall(`/player/play/${songId}`, { method: 'POST' });
            this.showToast(`${this.t('playing')}: ${result.song?.title}`, 'success');
            this.showNowPlaying();
            await this.updateStatus();
        } catch (error) {
            // Error handled in apiCall
        }
    }

    async queueSong(songId) {
        try {
            const result = await this.apiCall(`/player/queue/${songId}`, { method: 'POST' });
            this.showToast(`${this.t('addedToQueue')}: ${result.song?.title}`, 'success');
            await this.updateStatus();
        } catch (error) {
            // Error handled in apiCall
        }
    }

    async togglePlay() {
        if (this.playerState.is_playing) {
            await this.apiCall('/player/pause', { method: 'POST' });
        } else {
            await this.apiCall('/player/resume', { method: 'POST' });
        }
        await this.updateStatus();
    }

    async pause() {
        await this.apiCall('/player/pause', { method: 'POST' });
        await this.updateStatus();
    }

    async stop() {
        await this.apiCall('/player/stop', { method: 'POST' });
        await this.updateStatus();
    }

    // Library Views
    async showArtists() {
        this.navigateTo('artists');
        await this.loadArtists();
    }

    async loadArtists(search = '') {
        const grid = document.getElementById('artists-grid');
        grid.innerHTML = '<div class="loading"><div class="spinner"></div></div>';

        try {
            const artists = await this.apiCall(`/library/artists?limit=100${search ? `&search=${encodeURIComponent(search)}` : ''}`);

            if (artists.length === 0) {
                grid.innerHTML = `
                    <div class="empty-state">
                        <div class="empty-state-icon">🎤</div>
                        <div class="empty-state-text">${this.t('noArtists')}</div>
                        <div class="empty-state-subtext">${this.t('addMusic')}</div>
                    </div>
                `;
                return;
            }

            grid.innerHTML = artists.map(artist => `
                <div class="item-card" onclick="app.showArtistDetail(${artist.id})">
                    <div class="item-cover">
                        ${this.cover(artist.cover_art, artist.name)}
                    </div>
                    <div class="item-info">
                        <div class="item-title">${this.escapeHtml(artist.name)}</div>
                        <div class="item-subtitle">${this.count(artist.song_count || 0, 'nSongs')}</div>
                    </div>
                </div>
            `).join('');
        } catch (error) {
            grid.innerHTML = `<div class="empty-state">${this.t('failedArtists')}</div>`;
        }
    }

    async searchArtists(query) {
        await this.loadArtists(query);
    }

    async showArtistDetail(artistId) {
        this.navigateTo('artist-detail', { artistId });

        try {
            const artist = await this.apiCall(`/library/artists/${artistId}`);
            const albums = await this.apiCall(`/library/artists/${artistId}/albums`);
            const songs = await this.apiCall(`/library/artists/${artistId}/songs`);

            // Update header
            document.getElementById('artist-detail-header').innerHTML = `
                <div class="detail-cover">
                    ${this.cover(artist.cover_art, artist.name, false)}
                </div>
                <div class="detail-info">
                    <div class="detail-title">${this.escapeHtml(artist.name)}</div>
                    <div class="detail-subtitle">${this.count(artist.song_count || 0, 'nSongs')} • ${this.count(artist.album_count || 0, 'nAlbums')}</div>
                </div>
            `;

            // Update albums tab
            document.getElementById('artist-albums').innerHTML = albums.map(album => `
                <div class="item-card" onclick="app.showAlbumDetail(${album.id})">
                    <div class="item-cover">
                        ${this.cover(album.cover_art, album.title)}
                    </div>
                    <div class="item-info">
                        <div class="item-title">${this.escapeHtml(album.title)}</div>
                        <div class="item-subtitle">${album.year || this.t('unknownYear')} • ${this.count(album.song_count || 0, 'nSongs')}</div>
                    </div>
                </div>
            `).join('');

            // Update songs tab
            document.getElementById('artist-songs').innerHTML = this.renderSongList(songs);

        } catch (error) {
            this.showToast(this.t('failedArtist'), 'error');
        }
    }

    showArtistTab(tab) {
        document.querySelectorAll('.detail-tabs .tab-btn').forEach(btn => btn.classList.remove('active'));
        event.target.classList.add('active');

        document.getElementById('artist-albums').classList.toggle('hidden', tab !== 'albums');
        document.getElementById('artist-songs').classList.toggle('hidden', tab !== 'songs');
    }

    async showAlbums() {
        this.navigateTo('albums');
        await this.loadAlbums();
    }

    async loadAlbums(search = '') {
        const grid = document.getElementById('albums-grid');
        grid.innerHTML = '<div class="loading"><div class="spinner"></div></div>';

        try {
            const albums = await this.apiCall(`/library/albums?limit=100${search ? `&search=${encodeURIComponent(search)}` : ''}`);

            if (albums.length === 0) {
                grid.innerHTML = `
                    <div class="empty-state">
                        <div class="empty-state-icon">💿</div>
                        <div class="empty-state-text">${this.t('noAlbums')}</div>
                    </div>
                `;
                return;
            }

            grid.innerHTML = albums.map(album => `
                <div class="item-card" onclick="app.showAlbumDetail(${album.id})">
                    <div class="item-cover">
                        ${this.cover(album.cover_art, album.title)}
                    </div>
                    <div class="item-info">
                        <div class="item-title">${this.escapeHtml(album.title)}</div>
                        <div class="item-subtitle">${this.escapeHtml(album.artist_name || this.t('unknownArtist'))}</div>
                    </div>
                </div>
            `).join('');
        } catch (error) {
            grid.innerHTML = `<div class="empty-state">${this.t('failedAlbums')}</div>`;
        }
    }

    async searchAlbums(query) {
        await this.loadAlbums(query);
    }

    async showAlbumDetail(albumId) {
        this.navigateTo('album-detail', { albumId });

        try {
            const album = await this.apiCall(`/library/albums/${albumId}`);
            const songs = await this.apiCall(`/library/albums/${albumId}/songs`);

            document.getElementById('album-detail-header').innerHTML = `
                <div class="detail-cover">
                    ${this.cover(album.cover_art, album.title, false)}
                </div>
                <div class="detail-info">
                    <div class="detail-title">${this.escapeHtml(album.title)}</div>
                    <div class="detail-subtitle">${this.escapeHtml(album.artist_name || this.t('unknownArtist'))}</div>
                    <div class="detail-meta">${album.year || ''} • ${this.count(songs.length, 'nSongs')}</div>
                </div>
            `;

            document.getElementById('album-songs').innerHTML = this.renderSongList(songs);

        } catch (error) {
            this.showToast(this.t('failedAlbum'), 'error');
        }
    }

    async showGenres() {
        this.navigateTo('genres');

        const grid = document.getElementById('genres-grid');
        grid.innerHTML = '<div class="loading"><div class="spinner"></div></div>';

        try {
            const genres = await this.apiCall('/library/genres');

            if (genres.length === 0) {
                grid.innerHTML = `
                    <div class="empty-state">
                        <div class="empty-state-icon">🎸</div>
                        <div class="empty-state-text">${this.t('noGenres')}</div>
                    </div>
                `;
                return;
            }

            this.genres = genres;
            grid.innerHTML = genres.map(genre => `
                <div class="item-card" onclick="app.showGenreSongs(${genre.id})">
                    <div class="item-cover">${this.cover(null, genre.name)}</div>
                    <div class="item-info">
                        <div class="item-title">${this.escapeHtml(genre.name)}</div>
                        <div class="item-subtitle">${this.count(genre.song_count || 0, 'nSongs')}</div>
                    </div>
                </div>
            `).join('');
        } catch (error) {
            grid.innerHTML = `<div class="empty-state">${this.t('failedGenres')}</div>`;
        }
    }

    async showGenreSongs(genreId) {
        const genreName = this.genres.find(g => g.id === genreId)?.name || '';
        this.navigateTo('genre-songs', { genreId, genreName });

        document.getElementById('genre-title').textContent = genreName;
        const list = document.getElementById('genre-songs-list');
        list.innerHTML = '<div class="loading"><div class="spinner"></div></div>';

        try {
            const songs = await this.apiCall(`/library/genres/${genreId}/songs?limit=100`);
            list.innerHTML = this.renderSongList(songs);
        } catch (error) {
            list.innerHTML = `<div class="empty-state">${this.t('failedSongs')}</div>`;
        }
    }

    async showSongs() {
        this.navigateTo('songs');
        await this.loadSongs();
    }

    async loadSongs(search = '') {
        const list = document.getElementById('songs-list');
        list.innerHTML = '<div class="loading"><div class="spinner"></div></div>';

        try {
            const songs = await this.apiCall(`/library/songs?limit=100${search ? `&search=${encodeURIComponent(search)}` : ''}`);
            list.innerHTML = this.renderSongList(songs);
        } catch (error) {
            list.innerHTML = `<div class="empty-state">${this.t('failedSongs')}</div>`;
        }
    }

    async searchSongs(query) {
        await this.loadSongs(query);
    }

    renderSongList(songs) {
        if (songs.length === 0) {
            return `
                <div class="empty-state">
                    <div class="empty-state-icon">🎵</div>
                    <div class="empty-state-text">${this.t('noSongs')}</div>
                </div>
            `;
        }

        return songs.map((song, index) => `
            <div class="song-item ${this.playerState.current_song?.id === song.id ? 'playing' : ''}" data-song-id="${song.id}">
                <div class="song-number">${song.track_number || index + 1}</div>
                <div class="song-details" onclick="app.playSong(${song.id})">
                    <div class="song-title">${this.escapeHtml(song.title)}</div>
                    <div class="song-artist">${this.escapeHtml(song.artist_name || song.artist || this.t('unknownArtist'))}</div>
                </div>
                <div class="song-duration">${this.formatTime(song.duration)}</div>
                <div class="song-actions">
                    <button class="song-action-btn" onclick="event.stopPropagation(); app.queueSong(${song.id})" title="${this.t('addToQueue')}">
                        <svg viewBox="0 0 24 24" fill="currentColor">
                            <path d="M19 13h-6v6h-2v-6H5v-2h6V5h2v6h6v2z"/>
                        </svg>
                    </button>
                </div>
            </div>
        `).join('');
    }

    // YouTube
    async showYouTube() {
        this.navigateTo('youtube');
        const input = document.getElementById('youtube-search');
        if (input) input.focus();
        this.showKeyboard();
    }

    async searchYouTube() {
        const query = document.getElementById('youtube-search').value.trim();
        if (!query) return;

        const list = document.getElementById('youtube-results');
        list.innerHTML = '<div class="loading"><div class="spinner"></div></div>';

        try {
            const results = await this.apiCall('/youtube/search', {
                method: 'POST',
                body: JSON.stringify({ query, max_results: 15 })
            });

            if (results.length === 0) {
                list.innerHTML = `
                    <div class="empty-state">
                        <div class="empty-state-icon">📺</div>
                        <div class="empty-state-text">${this.t('noResults')}</div>
                    </div>
                `;
                return;
            }

            this.youtubeResults = results;
            list.innerHTML = results.map(video => `
                <div class="song-item">
                    <div class="song-number">
                        ${video.thumbnail
                    ? `<img src="${video.thumbnail}" alt="" style="width: 40px; height: 40px; border-radius: 4px; object-fit: cover;">`
                    : '📺'
                }
                    </div>
                    <div class="song-details" onclick="app.playYouTube('${video.video_id}')">
                        <div class="song-title">${this.escapeHtml(video.title)}</div>
                        <div class="song-artist">${this.escapeHtml(video.artist || 'YouTube')}</div>
                    </div>
                    <div class="song-duration">${this.formatTime(video.duration)}</div>
                    <div class="song-actions">
                        <button class="song-action-btn" onclick="event.stopPropagation(); app.queueYouTube('${video.video_id}')" title="${this.t('addToQueue')}">
                            <svg viewBox="0 0 24 24" fill="currentColor">
                                <path d="M19 13h-6v6h-2v-6H5v-2h6V5h2v6h6v2z"/>
                            </svg>
                        </button>
                    </div>
                </div>
            `).join('');
        } catch (error) {
            list.innerHTML = `<div class="empty-state">${this.t('failedYouTube')}</div>`;
        }
    }

    youtubeTitle(videoId) {
        return this.youtubeResults.find(v => v.video_id === videoId)?.title || '';
    }

    async playYouTube(videoId) {
        if (this.playerState.current_song) return this.queueYouTube(videoId);
        try {
            const result = await this.apiCall(`/youtube/play/${videoId}`, { method: 'POST' });
            this.showToast(`${this.t('playing')}: ${result.song?.title || this.youtubeTitle(videoId)}`, 'success');
            this.showNowPlaying();
            await this.updateStatus();
        } catch (error) {
            // Error handled in apiCall
        }
    }

    async queueYouTube(videoId) {
        try {
            const result = await this.apiCall(`/youtube/queue/${videoId}`, { method: 'POST' });
            this.showToast(`${this.t('addedToQueue')}: ${result.song?.title || this.youtubeTitle(videoId)}`, 'success');
            await this.updateStatus();
        } catch (error) {
            // Error handled in apiCall
        }
    }

    // Queue
    async showQueue() {
        this.navigateTo('queue');
        await this.loadQueue(true);
    }

    async loadQueue(fill = false) {
        const list = document.getElementById('queue-list');

        try {
            // Opening the screen fills an empty queue (the server decides) with similar tracks; removing the last one doesn't
            const empty = fill && this.playerState.current_song;
            const result = await this.apiCall(empty ? '/player/fill' : '/player/queue', { method: empty ? 'POST' : 'GET' });
            const queue = this.queueItems = result.queue || [];

            if (queue.length === 0) {
                list.innerHTML = `
                    <div class="empty-state">
                        <div class="empty-state-icon">📋</div>
                        <div class="empty-state-text">${this.t('queueEmpty')}</div>
                        <div class="empty-state-subtext">${this.t('addFromLibrary')}</div>
                    </div>
                `;
                return;
            }

            list.innerHTML = queue.map((item, index) => `
                <div class="song-item">
                    <div class="song-number">${index + 1}</div>
                    <div class="song-details">
                        <div class="song-title">${this.escapeHtml(item.title)}</div>
                        <div class="song-artist">${this.escapeHtml(item.artist || this.t('unknown'))}</div>
                    </div>
                    <div class="song-duration">${this.formatTime(item.duration)}</div>
                    <div class="song-actions">
                        <button class="song-action-btn" onclick="app.askRemove(${index})" title="${this.t('remove')}">
                            <svg viewBox="0 0 24 24" fill="currentColor">
                                <path d="M19 6.41L17.59 5 12 10.59 6.41 5 5 6.41 10.59 12 5 17.59 6.41 19 12 13.41 17.59 19 19 17.59 13.41 12z"/>
                            </svg>
                        </button>
                    </div>
                </div>
            `).join('');
        } catch (error) {
            list.innerHTML = `<div class="empty-state">${this.t('failedQueue')}</div>`;
        }
    }

    askRemove(index) {
        const item = this.queueItems[index];
        this.pendingRemove = { index, songId: item.song_id };
        document.getElementById('confirm-text').textContent = `${this.t('removeAsk')}: ${item.title}?`;
        document.getElementById('confirm').style.display = 'flex';
    }

    closeConfirm() {
        this.pendingRemove = null;
        document.getElementById('confirm').style.display = 'none';
    }

    async confirmRemove() {
        const pending = this.pendingRemove;
        this.closeConfirm();
        if (!pending) return;
        try {
            await this.apiCall(`/player/queue/${pending.index}?song_id=${pending.songId}`, { method: 'DELETE' });
        } catch (error) {
            // Error handled in apiCall
        }
        try {
            await this.loadQueue();
            await this.updateStatus();
        } catch (error) {
            // Error handled in apiCall
        }
    }

    // Now Playing
    showNowPlaying() {
        this.showScreen('now-playing');
        document.querySelectorAll('.nav-btn').forEach(btn => btn.classList.remove('active'));
        document.querySelectorAll('.nav-btn')[1].classList.add('active');
    }

    // On-Screen Keyboard
    showKeyboard() {
        this.oskTarget = document.getElementById('youtube-search');
        this.oskShifted = false;
        document.getElementById('osk').style.display = 'flex';
    }

    hideKeyboard() {
        document.getElementById('osk').style.display = 'none';
        this.oskTarget = null;
    }

    oskType(char) {
        if (!this.oskTarget) return;
        const ch = this.oskShifted ? char.toUpperCase() : char;
        this.oskTarget.value += ch;
        if (this.oskShifted) {
            this.oskShifted = false;
            document.getElementById('osk-shift').classList.remove('active');
        }
    }

    oskBackspace() {
        if (!this.oskTarget) return;
        this.oskTarget.value = this.oskTarget.value.slice(0, -1);
    }

    oskShift() {
        this.oskShifted = !this.oskShifted;
        document.getElementById('osk-shift').classList.toggle('active', this.oskShifted);
    }

    oskEnter() {
        this.hideKeyboard();
        this.searchYouTube();
    }

    // CRT glitch bursts: on screen changes and at random moments
    glitch() {
        const app = document.getElementById('app');
        app.classList.remove('glitching');
        void app.offsetWidth; // restart the animation
        app.classList.add('glitching');
        clearTimeout(this.glitchTimer);
        this.glitchTimer = setTimeout(() => app.classList.remove('glitching'), 300);
    }

    scheduleGlitch() {
        setTimeout(() => {
            this.glitch();
            this.scheduleGlitch();
        }, 4000 + Math.random() * 8000);
    }

    // Language
    t(key) {
        return I18N[this.lang][key] ?? I18N.en[key];
    }

    count(n, key) {
        const forms = this.t(key);
        return `${n} ${forms[new Intl.PluralRules(this.lang).select(n)] ?? forms.other}`;
    }

    setLanguage(lang) {
        this.lang = lang;
        localStorage.setItem('jokebox-lang', lang);
        document.documentElement.lang = lang;
        document.querySelectorAll('[data-i18n]').forEach(el => {
            el.textContent = this.t(el.dataset.i18n);
            // Button labels carry a copy of their text for the press glitch
            if (el.closest('button')) el.dataset.g = el.textContent;
        });
        document.querySelectorAll('[data-i18n-placeholder]').forEach(el => el.placeholder = this.t(el.dataset.i18nPlaceholder));
        document.querySelectorAll('.lang-btn').forEach(btn => btn.classList.toggle('active', btn.dataset.lang === lang));
        this.updateCooldownDisplay();
    }

    // Utilities
    showToast(message, type = 'info') {
        const toast = document.getElementById('toast');
        toast.textContent = message;
        toast.className = `toast ${type} show`;

        setTimeout(() => {
            toast.classList.remove('show');
        }, 3000);
    }

    clearSearch(inputId) {
        const input = document.getElementById(inputId);
        if (input) {
            input.value = '';
            input.dispatchEvent(new Event('input'));
            input.focus();
        }
    }

    formatTime(seconds) {
        if (!seconds || isNaN(seconds)) return '0:00';
        const mins = Math.floor(seconds / 60);
        const secs = Math.floor(seconds % 60);
        return `${mins}:${secs.toString().padStart(2, '0')}`;
    }

    // Album/artist art, or a generated cover showing the name's first letter
    cover(src, name, lazy = true) {
        if (src) return `<img src="${src}" alt="${this.escapeHtml(name)}"${lazy ? ' loading="lazy"' : ''}>`;
        const letter = this.escapeHtml((name || '').match(/[\p{L}\p{N}]/u)?.[0]?.toUpperCase() || 'K');
        return `<div class="cover-ph" data-letter="${letter}">${letter}</div>`;
    }

    escapeHtml(text) {
        if (!text) return '';
        const div = document.createElement('div');
        div.textContent = text;
        return div.innerHTML.replace(/"/g, '&quot;').replace(/'/g, '&#39;');
    }
}

// Initialize app
const app = new JokeboxApp();
