/**
 * Smart House Security System - Client-side Interactive Logic
 */

// Toast notification helper
function showToast(message, type = 'info') {
    const container = document.getElementById('toast-container');
    if (!container) return;

    const toast = document.createElement('div');
    toast.className = `toast toast-${type}`;
    
    let icon = 'fa-circle-info';
    if (type === 'success') icon = 'fa-circle-check text-success';
    if (type === 'danger') icon = 'fa-triangle-exclamation text-danger';

    toast.innerHTML = `
        <i class="fa-solid ${icon}"></i>
        <span>${message}</span>
    `;

    container.appendChild(toast);

    setTimeout(() => {
        toast.style.opacity = '0';
        toast.style.transform = 'translateX(100%)';
        toast.style.transition = 'all 0.3s ease';
        setTimeout(() => toast.remove(), 300);
    }, 4500);
}

// Test Email Trigger
async function triggerTestEmail() {
    showToast("Sending test intrusion alert...", "info");
    try {
        const response = await fetch('/api/test_email', { method: 'POST' });
        const data = await response.json();
        if (data.success) {
            showToast(data.message, "success");
        } else {
            showToast("Failed to send test alert: " + (data.error || "Unknown error"), "danger");
        }
    } catch (e) {
        showToast("Error connecting to server: " + e.message, "danger");
    }
}

// Global state for live enrollment snapshots
let enrollMediaStream = null;
let capturedSnapshots = [];
let isUsingBrowserWebcam = false;

// Enrollment Modal
async function openEnrollModal() {
    const modal = document.getElementById('enroll-modal');
    if (modal) modal.classList.add('show');
    capturedSnapshots = [];
    renderSnapshots();

    // Enable server-side enrollment mode so un-enrolled faces don't trigger intruder alerts
    try {
        fetch('/api/enroll_mode?active=true');
    } catch (e) {}

    // Start live camera stream by default if on webcam tab
    const webcamPane = document.getElementById('webcam-pane');
    if (webcamPane && webcamPane.style.display !== 'none') {
        await startEnrollWebcam();
    }
}

function closeEnrollModal() {
    const modal = document.getElementById('enroll-modal');
    if (modal) modal.classList.remove('show');
    stopEnrollWebcam();
    try {
        fetch('/api/enroll_mode?active=false');
    } catch (e) {}
}

let enrollPollTimer = null;

async function startEnrollWebcam() {
    const video = document.getElementById('enroll-video');
    const streamImg = document.getElementById('enroll-stream-img');
    const loading = document.getElementById('camera-loading');
    if (!streamImg && !video) return;

    if (loading) loading.style.display = 'flex';
    isUsingBrowserWebcam = false;

    if (video) {
        video.style.display = 'none';
        if (video.srcObject) {
            video.srcObject = null;
        }
    }
    if (streamImg) {
        streamImg.style.display = 'block';
        
        let enrollPolling = false;
        function pollEnrollFrame() {
            if (!streamImg || streamImg.style.display === 'none') return;
            const nextImg = new Image();
            nextImg.onload = () => {
                streamImg.src = nextImg.src;
                if (loading) loading.style.display = 'none';
                enrollPollTimer = setTimeout(pollEnrollFrame, 40);
            };
            nextImg.onerror = () => {
                enrollPollTimer = setTimeout(pollEnrollFrame, 300);
            };
            nextImg.src = '/api/camera_snapshot?mode=enroll&t=' + Date.now();
        }

        streamImg.src = '/video_feed?mode=enroll&t=' + Date.now();
        streamImg.onload = () => {
            if (loading) loading.style.display = 'none';
        };
        streamImg.onerror = () => {
            if (!enrollPolling) {
                enrollPolling = true;
                pollEnrollFrame();
            }
        };

        setTimeout(() => {
            if (!streamImg.complete || streamImg.naturalWidth === 0) {
                if (!enrollPolling) {
                    enrollPolling = true;
                    pollEnrollFrame();
                }
            }
        }, 1200);
    }
}

function stopEnrollWebcam() {
    if (enrollPollTimer) {
        clearTimeout(enrollPollTimer);
        enrollPollTimer = null;
    }
    if (enrollMediaStream) {
        try {
            enrollMediaStream.getTracks().forEach(track => track.stop());
        } catch (e) {}
        enrollMediaStream = null;
    }
    const video = document.getElementById('enroll-video');
    if (video) {
        video.srcObject = null;
        video.style.display = 'none';
    }
    const streamImg = document.getElementById('enroll-stream-img');
    if (streamImg) {
        streamImg.src = '';
    }
    isUsingBrowserWebcam = false;
}

function switchEnrollTab(tab) {
    const webcamBtn = document.getElementById('tab-webcam');
    const uploadBtn = document.getElementById('tab-upload');
    const webcamPane = document.getElementById('webcam-pane');
    const uploadPane = document.getElementById('upload-pane');

    if (tab === 'webcam') {
        webcamBtn.classList.add('active');
        uploadBtn.classList.remove('active');
        webcamPane.style.display = 'block';
        uploadPane.style.display = 'none';
        startEnrollWebcam();
    } else {
        uploadBtn.classList.add('active');
        webcamBtn.classList.remove('active');
        uploadPane.style.display = 'block';
        webcamPane.style.display = 'none';
        stopEnrollWebcam();
    }
}

async function captureWebcamSnapshot() {
    const video = document.getElementById('enroll-video');
    const wrapper = document.querySelector('.webcam-stream-wrapper');

    // Visual Flash effect
    if (wrapper) {
        wrapper.classList.add('flash-effect');
        setTimeout(() => wrapper.classList.remove('flash-effect'), 150);
    }

    // Method 1: If browser webcam is directly streaming to video element
    if (isUsingBrowserWebcam && video && video.srcObject && video.videoWidth) {
        const canvas = document.createElement('canvas');
        canvas.width = video.videoWidth;
        canvas.height = video.videoHeight;
        const ctx = canvas.getContext('2d');
        ctx.drawImage(video, 0, 0, canvas.width, canvas.height);

        const base64Data = canvas.toDataURL('image/jpeg', 0.92);
        capturedSnapshots.push(base64Data);
        renderSnapshots();
        showToast(`Captured snapshot #${capturedSnapshots.length}`, "success");
        return;
    }

    // Method 2: Capture raw frame directly from security camera backend
    try {
        const response = await fetch('/api/capture_frame', { method: 'POST' });
        const data = await response.json();
        if (data.success && data.image) {
            capturedSnapshots.push(data.image);
            renderSnapshots();
            showToast(`Captured snapshot #${capturedSnapshots.length}`, "success");
        } else {
            showToast("Camera frame not ready yet: " + (data.error || "Please wait"), "danger");
        }
    } catch (err) {
        showToast("Error capturing snapshot: " + err.message, "danger");
    }
}

async function autoCaptureSamples() {
    const btn = document.getElementById('btn-auto-snap');
    if (btn) {
        btn.disabled = true;
        btn.innerHTML = '<i class="fa-solid fa-camera fa-spin"></i> Capturing...';
    }

    showToast("Auto-Capturing 5 fast face angles...", "info");

    for (let i = 1; i <= 5; i++) {
        await captureWebcamSnapshot();
        await new Promise(r => setTimeout(r, 220));
    }

    showToast("Captured 5 face angles! Click 'Register & Whitelist' to finish.", "success");
    if (btn) {
        btn.disabled = false;
        btn.innerHTML = '<i class="fa-solid fa-camera-rotate"></i> Auto-Capture 5 Angles';
    }
}

function removeSnapshot(index) {
    capturedSnapshots.splice(index, 1);
    renderSnapshots();
}

function renderSnapshots() {
    const container = document.getElementById('captured-thumbnails');
    const counterText = document.getElementById('snapshot-count-text');
    if (!container) return;

    container.innerHTML = '';
    if (counterText) {
        counterText.innerHTML = `Face Snapshots: <strong>${capturedSnapshots.length}</strong> captured (1-5 recommended)`;
    }

    capturedSnapshots.forEach((dataUrl, idx) => {
        const thumb = document.createElement('div');
        thumb.className = 'snap-thumb-item';
        thumb.innerHTML = `
            <img src="${dataUrl}" alt="Snapshot ${idx+1}">
            <button type="button" class="btn-remove-snap" onclick="removeSnapshot(${idx})">&times;</button>
        `;
        container.appendChild(thumb);
    });
}

function previewUploadedPhotos(input) {
    const container = document.getElementById('upload-thumbnails');
    if (!container) return;
    container.innerHTML = '';

    if (input.files) {
        Array.from(input.files).forEach((file, idx) => {
            const reader = new FileReader();
            reader.onload = (e) => {
                const thumb = document.createElement('div');
                thumb.className = 'snap-thumb-item';
                thumb.innerHTML = `<img src="${e.target.result}" alt="Upload ${idx+1}">`;
                container.appendChild(thumb);
            };
            reader.readAsDataURL(file);
        });
    }
}

// Submit Family Enrollment
async function submitEnrollment(event) {
    event.preventDefault();
    const btn = document.getElementById('btn-submit-enroll');
    const form = document.getElementById('enroll-form');
    const formData = new FormData(form);

    // If using webcam captures, attach them
    if (capturedSnapshots.length > 0) {
        formData.append('webcam_snapshots', JSON.stringify(capturedSnapshots));
    }

    const filesInput = document.getElementById('photos-input');
    const hasFiles = filesInput && filesInput.files && filesInput.files.length > 0;

    if (capturedSnapshots.length === 0 && !hasFiles) {
        showToast("Please capture at least 1 photo snapshot or upload a photo.", "danger");
        return;
    }

    btn.disabled = true;
    btn.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i> Training Face AI...';

    try {
        const response = await fetch('/api/enroll', {
            method: 'POST',
            body: formData
        });

        const data = await response.json();

        if (data.success) {
            showToast(data.message, "success");
            closeEnrollModal();
            setTimeout(() => window.location.reload(), 1200);
        } else {
            showToast("Enrollment failed: " + (data.error || "Please ensure face is clearly visible"), "danger");
            btn.disabled = false;
            btn.innerHTML = '<i class="fa-solid fa-check"></i> Register & Whitelist';
        }
    } catch (e) {
        showToast("Network error: " + e.message, "danger");
        btn.disabled = false;
        btn.innerHTML = '<i class="fa-solid fa-check"></i> Register & Whitelist';
    }
}

// Delete Family Member
async function deleteFamilyMember(name) {
    if (!confirm(`Are you sure you want to remove "${name}" from the family registry? They will be treated as an unknown intruder upon entering.`)) {
        return;
    }

    try {
        const response = await fetch(`/api/delete_member/${encodeURIComponent(name)}`, {
            method: 'POST'
        });
        const data = await response.json();

        if (data.success) {
            showToast(`Removed "${name}" from family list.`, "success");
            const card = document.getElementById(`member-card-${name}`);
            if (card) {
                card.style.opacity = '0';
                card.style.transform = 'scale(0.9)';
                setTimeout(() => card.remove(), 300);
            } else {
                setTimeout(() => window.location.reload(), 800);
            }
        } else {
            showToast("Failed to delete member: " + data.error, "danger");
        }
    } catch (e) {
        showToast("Error: " + e.message, "danger");
    }
}

// Delete Intruder Log
async function deleteIntruderLog(filename) {
    if (!confirm("Delete this intruder record from log?")) return;

    try {
        const response = await fetch(`/api/delete_intruder/${encodeURIComponent(filename)}`, {
            method: 'POST'
        });
        const data = await response.json();

        if (data.success) {
            showToast("Log entry deleted.", "success");
            const card = document.getElementById(`card-${filename}`);
            if (card) {
                card.style.opacity = '0';
                setTimeout(() => card.remove(), 300);
            }
        } else {
            showToast("Failed to delete log: " + data.error, "danger");
        }
    } catch (e) {
        showToast("Error: " + e.message, "danger");
    }
}

// Photo Preview Modal
function openPhotoModal(imgSrc, timestamp) {
    const modal = document.getElementById('photo-modal');
    const modalImg = document.getElementById('modal-photo-img');
    const modalTime = document.getElementById('modal-photo-time');

    if (modal && modalImg) {
        modalImg.src = imgSrc;
        if (modalTime) modalTime.innerText = "Captured: " + timestamp;
        modal.classList.add('show');
    }
}

function closePhotoModal() {
    const modal = document.getElementById('photo-modal');
    if (modal) modal.classList.remove('show');
}

// Close modals when clicking outside modal-content
window.addEventListener('click', (e) => {
    const enrollModal = document.getElementById('enroll-modal');
    const photoModal = document.getElementById('photo-modal');

    if (e.target === enrollModal) closeEnrollModal();
    if (e.target === photoModal) closePhotoModal();
});

// High-Reliability Live Stream Controller (Dual-Mode MJPEG + Fast Frame-Loop Fallback)
function initLiveStream() {
    const streamImg = document.getElementById('stream-img');
    if (!streamImg) return;

    let isPolling = false;
    let fallbackTimer = null;

    function activatePolling() {
        if (isPolling) return;
        isPolling = true;
        console.log("Activating ultra-smooth direct frame streaming loop...");

        function fetchNextFrame() {
            const nextImg = new Image();
            nextImg.onload = () => {
                streamImg.src = nextImg.src;
                setTimeout(fetchNextFrame, 35); // ~30 FPS
            };
            nextImg.onerror = () => {
                setTimeout(fetchNextFrame, 300);
            };
            nextImg.src = '/api/camera_snapshot?t=' + Date.now();
        }
        fetchNextFrame();
    }

    // Try standard MJPEG first
    streamImg.src = '/video_feed?t=' + Date.now();

    streamImg.onerror = () => {
        activatePolling();
    };

    // If stream does not display a valid frame within 1.5s, switch to direct polling
    fallbackTimer = setTimeout(() => {
        if (!streamImg.complete || streamImg.naturalWidth === 0) {
            activatePolling();
        }
    }, 1500);

    streamImg.onload = () => {
        if (fallbackTimer) clearTimeout(fallbackTimer);
    };
}

// Global hook for stream error
function handleStreamError() {
    initLiveStream();
}

document.addEventListener('DOMContentLoaded', () => {
    initLiveStream();
});
