// Jokebox Frontend Application
class JokeboxApp {
    constructor() {
        this.apiBase = '';
        this.currentScreen = 'home';
        this.screenHistory = [];
        this.playerState = {
            isPlaying: false,
            currentSong: null,
            volume: 80,
            queueLength: 0,
            credits: 0,
            progress: 0,
            duration: 0
        };
        this.idleTimer = null;
        this.idleTimeout = 300000; // 5 minutes
        this.updateInterval = null;

        this.init();
    }

    init() {
        this.setupEventListeners();
        this.startStatusUpdates();
        this.resetIdleTimer();
        this.updateCreditDisplay();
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
            } else if (e.key === 'ArrowRight' || e.key === 'l') {
                this.nextSong();
            } else if (e.key === 'ArrowLeft' || e.key === 'j') {
                this.previousSong();
            } else if (e.key === 'ArrowUp') {
                this.adjustVolume(5);
            } else if (e.key === 'ArrowDown') {
                this.adjustVolume(-5);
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
                if (response.status === 402) {
                    this.showCreditModal();
                    throw new Error('Insufficient credits');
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
    }

    async updateStatus() {
        try {
            const status = await this.apiCall('/player/status');
            this.playerState = { ...this.playerState, ...status };
            this.updatePlayerUI();
            this.updateCreditDisplay();
        } catch (error) {
            // Silently fail on status updates
        }
    }

    updatePlayerUI() {
        const { isPlaying, currentSong, volume, queueLength, progress, duration } = this.playerState;

        // Update play button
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
            titleEl.textContent = currentSong.title || 'Unknown';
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

        // Update volume
        const volumeFill = document.getElementById('volume-fill');
        if (volumeFill) {
            volumeFill.style.width = `${volume}%`;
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
            if (currentSong.album?.cover_art || currentSong.cover_art) {
                const coverUrl = currentSong.album?.cover_art || currentSong.cover_art;
                albumArt.innerHTML = `<img src="${coverUrl}" alt="Album Art">`;
            } else {
                albumArt.innerHTML = '<div class="album-art-placeholder">🎵</div>';
            }
        }
    }

    updateCreditDisplay() {
        const creditCount = document.getElementById('credit-count');
        if (creditCount) {
            creditCount.textContent = this.playerState.credits || 0;
        }
    }

    // Player Controls
    async playSong(songId) {
        try {
            const result = await this.apiCall(`/player/play/${songId}`, { method: 'POST' });
            this.showToast(`Playing: ${result.song?.title}`, 'success');
            this.showNowPlaying();
            await this.updateStatus();
        } catch (error) {
            // Error handled in apiCall
        }
    }

    async queueSong(songId) {
        try {
            const result = await this.apiCall(`/player/queue/${songId}`, { method: 'POST' });
            this.showToast(`Added to queue: ${result.song?.title}`, 'success');
            await this.updateStatus();
        } catch (error) {
            // Error handled in apiCall
        }
    }

    async togglePlay() {
        if (this.playerState.isPlaying) {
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

    async nextSong() {
        await this.apiCall('/player/next', { method: 'POST' });
        await this.updateStatus();
    }

    async previousSong() {
        await this.apiCall('/player/previous', { method: 'POST' });
        await this.updateStatus();
    }

    async adjustVolume(delta) {
        const newVolume = Math.max(0, Math.min(100, this.playerState.volume + delta));
        await this.apiCall(`/player/volume/${newVolume}`, { method: 'POST' });
        await this.updateStatus();
    }

    async setVolume(volume) {
        await this.apiCall(`/player/volume/${volume}`, { method: 'POST' });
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
                        <div class="empty-state-text">No artists found</div>
                        <div class="empty-state-subtext">Add music to the library</div>
                    </div>
                `;
                return;
            }

            grid.innerHTML = artists.map(artist => `
                <div class="item-card" onclick="app.showArtistDetail(${artist.id})">
                    <div class="item-cover">
                        ${artist.cover_art
                    ? `<img src="${artist.cover_art}" alt="${artist.name}" loading="lazy">`
                    : '🎤'
                }
                    </div>
                    <div class="item-info">
                        <div class="item-title">${this.escapeHtml(artist.name)}</div>
                        <div class="item-subtitle">${artist.song_count || 0} songs</div>
                    </div>
                </div>
            `).join('');
        } catch (error) {
            grid.innerHTML = '<div class="empty-state">Failed to load artists</div>';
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
                    ${artist.cover_art
                    ? `<img src="${artist.cover_art}" alt="${artist.name}">`
                    : '🎤'
                }
                </div>
                <div class="detail-info">
                    <div class="detail-title">${this.escapeHtml(artist.name)}</div>
                    <div class="detail-subtitle">${artist.song_count || 0} songs • ${artist.album_count || 0} albums</div>
                </div>
            `;

            // Update albums tab
            document.getElementById('artist-albums').innerHTML = albums.map(album => `
                <div class="item-card" onclick="app.showAlbumDetail(${album.id})">
                    <div class="item-cover">
                        ${album.cover_art
                    ? `<img src="${album.cover_art}" alt="${album.title}" loading="lazy">`
                    : '💿'
                }
                    </div>
                    <div class="item-info">
                        <div class="item-title">${this.escapeHtml(album.title)}</div>
                        <div class="item-subtitle">${album.year || 'Unknown year'} • ${album.song_count || 0} songs</div>
                    </div>
                </div>
            `).join('');

            // Update songs tab
            document.getElementById('artist-songs').innerHTML = this.renderSongList(songs);

        } catch (error) {
            this.showToast('Failed to load artist', 'error');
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
                        <div class="empty-state-text">No albums found</div>
                    </div>
                `;
                return;
            }

            grid.innerHTML = albums.map(album => `
                <div class="item-card" onclick="app.showAlbumDetail(${album.id})">
                    <div class="item-cover">
                        ${album.cover_art
                    ? `<img src="${album.cover_art}" alt="${album.title}" loading="lazy">`
                    : '💿'
                }
                    </div>
                    <div class="item-info">
                        <div class="item-title">${this.escapeHtml(album.title)}</div>
                        <div class="item-subtitle">${this.escapeHtml(album.artist_name || 'Unknown Artist')}</div>
                    </div>
                </div>
            `).join('');
        } catch (error) {
            grid.innerHTML = '<div class="empty-state">Failed to load albums</div>';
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
                    ${album.cover_art
                    ? `<img src="${album.cover_art}" alt="${album.title}">`
                    : '💿'
                }
                </div>
                <div class="detail-info">
                    <div class="detail-title">${this.escapeHtml(album.title)}</div>
                    <div class="detail-subtitle">${this.escapeHtml(album.artist_name || 'Unknown Artist')}</div>
                    <div class="detail-meta">${album.year || ''} • ${songs.length} songs</div>
                </div>
            `;

            document.getElementById('album-songs').innerHTML = this.renderSongList(songs);

        } catch (error) {
            this.showToast('Failed to load album', 'error');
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
                        <div class="empty-state-text">No genres found</div>
                    </div>
                `;
                return;
            }

            grid.innerHTML = genres.map(genre => `
                <div class="item-card" onclick="app.showGenreSongs(${genre.id}, '${this.escapeHtml(genre.name)}')">
                    <div class="item-cover">🎸</div>
                    <div class="item-info">
                        <div class="item-title">${this.escapeHtml(genre.name)}</div>
                        <div class="item-subtitle">${genre.song_count || 0} songs</div>
                    </div>
                </div>
            `).join('');
        } catch (error) {
            grid.innerHTML = '<div class="empty-state">Failed to load genres</div>';
        }
    }

    async showGenreSongs(genreId, genreName) {
        this.navigateTo('genre-songs', { genreId, genreName });

        document.getElementById('genre-title').textContent = genreName;
        const list = document.getElementById('genre-songs-list');
        list.innerHTML = '<div class="loading"><div class="spinner"></div></div>';

        try {
            const songs = await this.apiCall(`/library/genres/${genreId}/songs?limit=100`);
            list.innerHTML = this.renderSongList(songs);
        } catch (error) {
            list.innerHTML = '<div class="empty-state">Failed to load songs</div>';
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
            list.innerHTML = '<div class="empty-state">Failed to load songs</div>';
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
                    <div class="empty-state-text">No songs found</div>
                </div>
            `;
        }

        return songs.map((song, index) => `
            <div class="song-item ${this.playerState.currentSong?.id === song.id ? 'playing' : ''}" data-song-id="${song.id}">
                <div class="song-number">${song.track_number || index + 1}</div>
                <div class="song-details" onclick="app.playSong(${song.id})">
                    <div class="song-title">${this.escapeHtml(song.title)}</div>
                    <div class="song-artist">${this.escapeHtml(song.artist_name || song.artist || 'Unknown Artist')}</div>
                </div>
                <div class="song-duration">${this.formatTime(song.duration)}</div>
                <div class="song-actions">
                    <button class="song-action-btn" onclick="event.stopPropagation(); app.queueSong(${song.id})" title="Add to queue">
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
                        <div class="empty-state-text">No results found</div>
                    </div>
                `;
                return;
            }

            list.innerHTML = results.map(video => `
                <div class="song-item">
                    <div class="song-number">
                        ${video.thumbnail
                    ? `<img src="${video.thumbnail}" alt="" style="width: 40px; height: 40px; border-radius: 4px; object-fit: cover;">`
                    : '📺'
                }
                    </div>
                    <div class="song-details" onclick="app.playYouTube('${video.video_id}', '${this.escapeHtml(video.title)}')">
                        <div class="song-title">${this.escapeHtml(video.title)}</div>
                        <div class="song-artist">${this.escapeHtml(video.artist || 'YouTube')}</div>
                    </div>
                    <div class="song-duration">${this.formatTime(video.duration)}</div>
                    <div class="song-actions">
                        <button class="song-action-btn" onclick="event.stopPropagation(); app.queueYouTube('${video.video_id}', '${this.escapeHtml(video.title)}')" title="Add to queue">
                            <svg viewBox="0 0 24 24" fill="currentColor">
                                <path d="M19 13h-6v6h-2v-6H5v-2h6V5h2v6h6v2z"/>
                            </svg>
                        </button>
                    </div>
                </div>
            `).join('');
        } catch (error) {
            list.innerHTML = '<div class="empty-state">Failed to search YouTube</div>';
        }
    }

    async playYouTube(videoId, title) {
        try {
            const result = await this.apiCall(`/youtube/play/${videoId}`, { method: 'POST' });
            this.showToast(`Playing: ${result.song?.title || title}`, 'success');
            this.showNowPlaying();
            await this.updateStatus();
        } catch (error) {
            // Error handled in apiCall
        }
    }

    async queueYouTube(videoId, title) {
        try {
            const result = await this.apiCall(`/youtube/queue/${videoId}`, { method: 'POST' });
            this.showToast(`Added to queue: ${result.song?.title || title}`, 'success');
            await this.updateStatus();
        } catch (error) {
            // Error handled in apiCall
        }
    }

    // Queue
    async showQueue() {
        this.navigateTo('queue');
        await this.loadQueue();
    }

    async loadQueue() {
        const list = document.getElementById('queue-list');

        try {
            const result = await this.apiCall('/player/queue');
            const queue = result.queue || [];

            if (queue.length === 0) {
                list.innerHTML = `
                    <div class="empty-state">
                        <div class="empty-state-icon">📋</div>
                        <div class="empty-state-text">Queue is empty</div>
                        <div class="empty-state-subtext">Add songs from the library</div>
                    </div>
                `;
                return;
            }

            list.innerHTML = queue.map((item, index) => `
                <div class="song-item">
                    <div class="song-number">${index + 1}</div>
                    <div class="song-details">
                        <div class="song-title">${this.escapeHtml(item.title)}</div>
                        <div class="song-artist">${this.escapeHtml(item.artist || 'Unknown')}</div>
                    </div>
                    <div class="song-duration">${this.formatTime(item.duration)}</div>
                    <div class="song-actions">
                        <button class="song-action-btn" onclick="app.removeFromQueue(${index})" title="Remove">
                            <svg viewBox="0 0 24 24" fill="currentColor">
                                <path d="M19 6.41L17.59 5 12 10.59 6.41 5 5 6.41 10.59 12 5 17.59 6.41 19 12 13.41 17.59 19 19 17.59 13.41 12z"/>
                            </svg>
                        </button>
                    </div>
                </div>
            `).join('');
        } catch (error) {
            list.innerHTML = '<div class="empty-state">Failed to load queue</div>';
        }
    }

    async clearQueue() {
        try {
            await this.apiCall('/player/queue', { method: 'DELETE' });
            this.showToast('Queue cleared', 'success');
            await this.loadQueue();
            await this.updateStatus();
        } catch (error) {
            // Error handled in apiCall
        }
    }

    async removeFromQueue(position) {
        try {
            await this.apiCall(`/player/queue/${position}`, { method: 'DELETE' });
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

    // Credit Modal
    showCreditModal() {
        const modal = document.getElementById('credit-modal');
        modal.classList.add('active');
    }

    closeCreditModal() {
        const modal = document.getElementById('credit-modal');
        modal.classList.remove('active');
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

    escapeHtml(text) {
        if (!text) return '';
        const div = document.createElement('div');
        div.textContent = text;
        return div.innerHTML;
    }
}

// Initialize app
const app = new JokeboxApp();
