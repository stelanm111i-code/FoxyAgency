// State Management
let appConfig = { cameras: [] };
let activeCameraId = 1;
let deletingCameraId = null;

// DOM Elements
const cameraTabsContainer = document.getElementById('camera-tabs');
const btnAddCamera = document.getElementById('btn-add-camera');
const playlistGrid = document.getElementById('playlist-grid');
const previewImage = document.getElementById('preview-image');
const overlayCameraName = document.getElementById('overlay-camera-name');
const overlayRecIndicator = document.getElementById('overlay-rec-indicator');
const overlayTimeStamp = document.getElementById('overlay-time-stamp');
const standbyOverlay = document.getElementById('standby-overlay');
const currentPlayingFilename = document.getElementById('current-playing-filename');
const systemTimeDisplay = document.getElementById('system-time');

// Control Buttons
const btnPlayStatus = document.getElementById('btn-play-status');
const btnStopStream = document.getElementById('btn-stop-stream');

// Modal Elements
const confirmModal = document.getElementById('confirm-modal');
const modalCamName = document.getElementById('modal-cam-name');
const btnModalCancel = document.getElementById('btn-modal-cancel');
const btnModalConfirm = document.getElementById('btn-modal-confirm');

// ==========================================================================
// Initialization
// ==========================================================================
document.addEventListener('DOMContentLoaded', () => {
    fetchConfig(true); // Load config and initialize first active camera
    initClock();
    initEventListeners();
});

// Clock overlay updates
function initClock() {
    setInterval(() => {
        const now = new Date();
        const timeStr = now.toTimeString().split(' ')[0];
        
        // System time in header
        if (systemTimeDisplay) systemTimeDisplay.textContent = timeStr;
        
        // Video overlay timestamp
        if (overlayTimeStamp) {
            const year = now.getFullYear();
            const month = String(now.getMonth() + 1).padStart(2, '0');
            const day = String(now.getDate()).padStart(2, '0');
            overlayTimeStamp.textContent = `${year}-${month}-${day} ${timeStr}`;
        }
    }, 1000);
}

// Register global event listeners
function initEventListeners() {
    btnAddCamera.addEventListener('click', addCamera);
    btnStopStream.addEventListener('click', stopActiveStream);
    btnPlayStatus.addEventListener('click', () => {
        // Toggle play if there are videos in playlist
        const activeCam = getActiveCamera();
        if (activeCam && activeCam.playlist.length > 0) {
            const nextPlayIdx = activeCam.active_video_index === -1 ? 0 : activeCam.active_video_index;
            playVideo(nextPlayIdx);
        }
    });

    // Modal listeners
    btnModalCancel.addEventListener('click', hideDeleteConfirmation);
    btnModalConfirm.addEventListener('click', confirmDeleteCamera);
}

// ==========================================================================
// API Operations
// ==========================================================================

// Fetch config from server
async function fetchConfig(setInitialActive = false) {
    try {
        const response = await fetch('/api/config');
        appConfig = await response.json();
        
        if (appConfig.cameras.length > 0) {
            if (setInitialActive) {
                // Default to the first camera ID
                activeCameraId = appConfig.cameras[0].id;
            }
            updateUI();
        } else {
            // Safe fallback if config has no cameras
            activeCameraId = 1;
            addCamera();
        }
    } catch (err) {
        console.error("Error fetching config:", err);
    }
}

// Add a new camera tab (max 9)
async function addCamera() {
    try {
        const response = await fetch('/api/camera/add', { method: 'POST' });
        const data = await response.json();
        
        if (data.success) {
            appConfig = data.config;
            activeCameraId = data.camera.id; // Switch to the newly created camera
            updateUI();
        } else {
            alert(data.message || "Ошибка добавления камеры.");
        }
    } catch (err) {
        console.error("Error adding camera:", err);
    }
}

// Rename a camera tab
async function renameCamera(cameraId, newName) {
    try {
        const response = await fetch('/api/camera/rename', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ camera_id: cameraId, name: newName })
        });
        const data = await response.json();
        
        if (data.success) {
            appConfig = data.config;
            updateUI();
        } else {
            alert(data.message || "Ошибка изменения имени.");
            updateUI(); // Reset UI state on error
        }
    } catch (err) {
        console.error("Error renaming camera:", err);
        updateUI();
    }
}

// Request camera deletion (shows modal confirmation)
function requestDeleteCamera(cameraId, cameraName, e) {
    e.stopPropagation(); // Avoid switching camera tab click
    deletingCameraId = cameraId;
    modalCamName.textContent = `"${cameraName}"`;
    confirmModal.classList.add('open');
}

function hideDeleteConfirmation() {
    confirmModal.classList.remove('open');
    deletingCameraId = null;
}

// Confirm deletion of the camera
async function confirmDeleteCamera() {
    if (!deletingCameraId) return;
    
    try {
        const response = await fetch('/api/camera/delete', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ camera_id: deletingCameraId })
        });
        const data = await response.json();
        
        if (data.success) {
            appConfig = data.config;
            
            // If the deleted camera was the active one, switch active to the first available camera
            if (activeCameraId === deletingCameraId) {
                if (appConfig.cameras.length > 0) {
                    activeCameraId = appConfig.cameras[0].id;
                } else {
                    activeCameraId = null;
                }
            }
            
            hideDeleteConfirmation();
            updateUI();
        } else {
            alert(data.message || "Ошибка удаления камеры.");
            hideDeleteConfirmation();
        }
    } catch (err) {
        console.error("Error deleting camera:", err);
        hideDeleteConfirmation();
    }
}

// Add files to the current camera playlist
async function addVideosToPlaylist() {
    try {
        // Show indicator that file dialogue is waiting
        standbyOverlay.querySelector('p').textContent = "Ожидание выбора файлов...";
        standbyOverlay.style.opacity = '1';
        standbyOverlay.style.pointerEvents = 'auto';

        const response = await fetch('/api/video/add', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ camera_id: activeCameraId })
        });
        const data = await response.json();
        
        if (data.success) {
            const activeCam = appConfig.cameras.find(c => c.id === activeCameraId);
            if (activeCam) {
                activeCam.playlist = data.playlist;
                renderPlaylist();
                
                // If no video was playing, automatically start playing the first added video
                if (activeCam.active_video_index === -1 && data.playlist.length > 0) {
                    playVideo(data.playlist.length - data.added.length); // Play first newly added video
                }
            }
        }
    } catch (err) {
        console.error("Error adding video:", err);
    } finally {
        // Hide overlay
        standbyOverlay.style.opacity = '0';
        standbyOverlay.style.pointerEvents = 'none';
        standbyOverlay.querySelector('p').textContent = "Инициализация видеопотока...";
    }
}

// Play selected video in playlist
async function playVideo(videoIndex) {
    try {
        const response = await fetch('/api/video/play', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ camera_id: activeCameraId, video_index: videoIndex })
        });
        const data = await response.json();
        
        if (data.success) {
            const activeCam = getActiveCamera();
            if (activeCam) {
                activeCam.active_video_index = videoIndex;
                renderPlaylist();
                updatePlaybackControls();
            }
        }
    } catch (err) {
        console.error("Error playing video:", err);
    }
}

// Stop current stream on active camera
async function stopActiveStream() {
    try {
        const response = await fetch('/api/video/stop', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ camera_id: activeCameraId })
        });
        const data = await response.json();
        
        if (data.success) {
            const activeCam = getActiveCamera();
            if (activeCam) {
                activeCam.active_video_index = -1;
                renderPlaylist();
                updatePlaybackControls();
            }
        }
    } catch (err) {
        console.error("Error stopping stream:", err);
    }
}

// ==========================================================================
// UI Rendering & Manipulation
// ==========================================================================

function getActiveCamera() {
    return appConfig.cameras.find(c => c.id === activeCameraId);
}

function updateUI() {
    renderTabs();
    
    const activeCam = getActiveCamera();
    if (activeCam) {
        // Update overlay labels
        overlayCameraName.textContent = activeCam.name.toUpperCase();
        
        // Show standby overlay briefly during camera source switch
        standbyOverlay.style.opacity = '1';
        standbyOverlay.style.pointerEvents = 'auto';
        
        // Switch preview source to the MJPEG endpoint
        // Appending timestamp to URL to force reload and bypass cached feeds
        previewImage.src = `/video_feed/${activeCameraId}?t=${Date.now()}`;
        
        // Hide standby loader after image loads
        previewImage.onload = () => {
            standbyOverlay.style.opacity = '0';
            standbyOverlay.style.pointerEvents = 'none';
        };
        
        renderPlaylist();
        updatePlaybackControls();
    } else {
        previewImage.src = '';
        overlayCameraName.textContent = 'НЕТ КАМЕРЫ';
        standbyOverlay.style.opacity = '1';
        standbyOverlay.style.pointerEvents = 'auto';
        standbyOverlay.querySelector('p').textContent = "Нажмите + для создания камеры";
        playlistGrid.innerHTML = '';
        currentPlayingFilename.textContent = 'Нет трансляции';
    }
}

function renderTabs() {
    cameraTabsContainer.innerHTML = '';
    
    appConfig.cameras.forEach(cam => {
        const isTabActive = cam.id === activeCameraId;
        const tabEl = document.createElement('div');
        tabEl.className = `camera-tab ${isTabActive ? 'active' : ''}`;
        
        // Label span
        const labelSpan = document.createElement('span');
        labelSpan.className = 'tab-label';
        labelSpan.textContent = cam.name;
        
        // Add double click renaming
        labelSpan.addEventListener('dblclick', (e) => {
            e.stopPropagation(); // Avoid switching camera tab trigger
            
            const inputEl = document.createElement('input');
            inputEl.type = 'text';
            inputEl.className = 'tab-input-edit';
            inputEl.value = cam.name;
            
            tabEl.replaceChild(inputEl, labelSpan);
            inputEl.focus();
            inputEl.select();
            
            const finishRename = () => {
                const newName = inputEl.value.trim();
                if (newName && newName !== cam.name) {
                    renameCamera(cam.id, newName);
                } else {
                    tabEl.replaceChild(labelSpan, inputEl);
                }
            };
            
            inputEl.addEventListener('blur', finishRename);
            inputEl.addEventListener('keydown', (evt) => {
                if (evt.key === 'Enter') finishRename();
                if (evt.key === 'Escape') tabEl.replaceChild(labelSpan, inputEl);
            });
        });
        
        tabEl.appendChild(labelSpan);
        
        // Tab click to select camera
        tabEl.addEventListener('click', () => {
            if (activeCameraId !== cam.id) {
                activeCameraId = cam.id;
                updateUI();
            }
        });
        
        // Close button (always show but confirm on delete)
        const closeBtn = document.createElement('span');
        closeBtn.className = 'close-tab-btn';
        closeBtn.innerHTML = '<i class="fa-solid fa-xmark"></i>';
        closeBtn.title = "Закрыть камеру";
        closeBtn.addEventListener('click', (e) => requestDeleteCamera(cam.id, cam.name, e));
        tabEl.appendChild(closeBtn);
        
        cameraTabsContainer.appendChild(tabEl);
    });
    
    // Hide or show the add button depending on the camera count (limit 9)
    if (appConfig.cameras.length >= 9) {
        btnAddCamera.style.display = 'none';
    } else {
        btnAddCamera.style.display = 'flex';
    }
}

function renderPlaylist() {
    playlistGrid.innerHTML = '';
    const activeCam = getActiveCamera();
    if (!activeCam) return;
    
    // 1. Render all videos in playlist
    activeCam.playlist.forEach((video, index) => {
        const isVideoActive = index === activeCam.active_video_index;
        
        const card = document.createElement('div');
        card.className = `playlist-card ${isVideoActive ? 'active' : ''}`;
        
        // Thumbnail wrapper
        const thumbDiv = document.createElement('div');
        thumbDiv.className = 'playlist-thumb';
        
        const img = document.createElement('img');
        img.src = video.thumbnail || '/static/placeholder_thumb.jpg';
        img.alt = video.name;
        thumbDiv.appendChild(img);
        
        // If active, show LIVE badge
        if (isVideoActive) {
            const badge = document.createElement('span');
            badge.className = 'active-badge';
            badge.textContent = 'LIVE';
            thumbDiv.appendChild(badge);
        }
        
        card.appendChild(thumbDiv);
        
        // Title wrapper
        const titleDiv = document.createElement('div');
        titleDiv.className = 'playlist-card-title';
        titleDiv.textContent = video.name;
        card.appendChild(titleDiv);
        
        // Card click to play this video
        card.addEventListener('click', () => {
            if (!isVideoActive) {
                playVideo(index);
            }
        });
        
        playlistGrid.appendChild(card);
    });
    
    // 2. Render the "Add Video" card at the end of playlist
    const addCard = document.createElement('div');
    addCard.className = 'playlist-card add-card';
    addCard.innerHTML = `
        <div class="add-card-content">
            <i class="fa-solid fa-file-video"></i>
            <span>Добавить</span>
        </div>
    `;
    addCard.addEventListener('click', addVideosToPlaylist);
    playlistGrid.appendChild(addCard);
}

function updatePlaybackControls() {
    const activeCam = getActiveCamera();
    if (!activeCam) return;
    
    const activeIdx = activeCam.active_video_index;
    const hasPlaylist = activeCam.playlist.length > 0;
    
    if (activeIdx !== -1 && activeIdx < activeCam.playlist.length) {
        // Something is playing
        btnPlayStatus.classList.add('active');
        btnPlayStatus.querySelector('i').className = 'fa-solid fa-pause';
        btnPlayStatus.title = "Приостановить (показывать заставку)";
        btnPlayStatus.disabled = false;
        
        // Toggle action: when clicked now, it stops stream (standby)
        btnPlayStatus.onclick = stopActiveStream;
        
        currentPlayingFilename.textContent = activeCam.playlist[activeIdx].name;
        overlayRecIndicator.style.display = 'flex';
    } else {
        // Standby
        btnPlayStatus.classList.remove('active');
        btnPlayStatus.querySelector('i').className = 'fa-solid fa-play';
        btnPlayStatus.title = "Начать трансляцию";
        
        // Toggle action: play first video or nothing if empty
        btnPlayStatus.onclick = () => {
            if (hasPlaylist) playVideo(0);
        };
        btnPlayStatus.disabled = !hasPlaylist;
        
        currentPlayingFilename.textContent = 'Нет трансляции (Заставка)';
        overlayRecIndicator.style.display = 'none';
    }
}
