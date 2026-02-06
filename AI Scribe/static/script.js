let sessionId = null;
let audioContext;
let processor;
let input;
let globalStream;
let isPaused = false;


function showTab(tabName) {
    document.querySelectorAll('.tab-content').forEach(el => el.classList.remove('active'));
    document.querySelectorAll('.tab-btn').forEach(el => el.classList.remove('active'));
    document.getElementById(tabName).classList.add('active');

    const buttons = document.querySelectorAll('.tab-btn');
    if (tabName === 'upload') buttons[0].classList.add('active');
    else buttons[1].classList.add('active');
}

async function uploadDetails() {
    const fileInput = document.getElementById('fileInput');
    const statusDiv = document.getElementById('uploadStatus');

    if (!fileInput.files[0]) {
        alert("Please select a file first.");
        return;
    }

    statusDiv.textContent = "Converting audio...";
    document.getElementById('uploadBtn').disabled = true;

    try {
        // Client-side conversion to WAV
        const file = fileInput.files[0];
        const wavBlob = await convertFileToWav(file);

        statusDiv.textContent = "Uploading & Transcribing...";

        const formData = new FormData();
        // Send as .wav so backend is happy
        formData.append('file', new File([wavBlob], "converted.wav", { type: "audio/wav" }));

        const response = await fetch('/api/transcribe-file', {
            method: 'POST',
            body: formData
        });

        const data = await response.json();

        if (data.error) {
            statusDiv.textContent = "Error: " + data.error;
        } else {
            statusDiv.textContent = "Done!";
            document.getElementById('finalTranscript').value = data.transcript;
            document.getElementById('clinicalNote').value = data.clinical_note;
        }
    } catch (e) {
        statusDiv.textContent = "Error: " + e.message;
        console.error(e);
    } finally {
        document.getElementById('uploadBtn').disabled = false;
    }
}

async function convertFileToWav(file) {
    if (!audioContext) {
        audioContext = new (window.AudioContext || window.webkitAudioContext)();
    }

    const arrayBuffer = await file.arrayBuffer();
    const audioBuffer = await audioContext.decodeAudioData(arrayBuffer);

    // Flatten/Interleave channels if needed, but for simplicity let's take channel 0 (mono)
    // or mix them. Azure handles mono fine.
    const samples = audioBuffer.getChannelData(0);

    // Resample if necessary? Azure likes 16k usually but SDK handles 44.1/48k file inputs fine.
    // Let's encode to 16kHz for consistency with Live mode and smaller upload size.
    const downsampled = downsampleBuffer(samples, audioBuffer.sampleRate, 16000);
    const wavView = encodeWAV(downsampled, 16000);

    return new Blob([wavView], { type: 'audio/wav' });
}

async function startRecording() {
    try {
        // Init Session
        const startRes = await fetch('/api/start-live', { method: 'POST' });
        const startData = await startRes.json();
        sessionId = startData.session_id;

        // Init Audio
        audioContext = new (window.AudioContext || window.webkitAudioContext)({ sampleRate: 16000 });
        const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        globalStream = stream;

        input = audioContext.createMediaStreamSource(stream);
        // Create 16k buffer size ~ 1second processing chunks
        processor = audioContext.createScriptProcessor(16384, 1, 1);

        input.connect(processor);
        processor.connect(audioContext.destination);

        document.getElementById('startBtn').disabled = true;
        document.getElementById('pauseBtn').disabled = false;
        document.getElementById('stopBtn').disabled = false;
        document.getElementById('recordingIndicator').classList.remove('hidden');
        document.getElementById('liveText').textContent = "";

        // Reset pause state
        isPaused = false;
        updatePauseButtonUI();

        processor.onaudioprocess = function (e) {
            if (isPaused) return; // Skip processing if paused

            const left = e.inputBuffer.getChannelData(0);
            // Downsample and Encode
            // Context is already 16000 ideally, but verify
            const d = downsampleBuffer(left, audioContext.sampleRate, 16000);
            const wavView = encodeWAV(d, 16000); // from wav_encoder.js
            const blob = new Blob([wavView], { type: 'audio/wav' });
            sendChunk(blob);
        };

    } catch (err) {
        alert("Microphone access denied or error: " + err.message);
        console.error(err);
    }
}

async function sendChunk(blob) {
    if (!sessionId) return;

    const formData = new FormData();
    formData.append('audio_data', blob);
    formData.append('session_id', sessionId);

    try {
        const res = await fetch('/api/process-audio-chunk', {
            method: 'POST',
            body: formData
        });
        const data = await res.json();

        if (data.transcript_chunk) {
            const liveText = document.getElementById('liveText');
            liveText.textContent += " " + data.transcript_chunk;
            document.getElementById('finalTranscript').value += " " + data.transcript_chunk;
        } else if (data.error) {
            console.warn("Chunk error:", data.error);
        }
    } catch (e) {
        console.error("Chunk upload failed", e);
    }
}

function togglePause() {
    isPaused = !isPaused;
    updatePauseButtonUI();

    const indicator = document.getElementById('recordingIndicator');
    if (isPaused) {
        indicator.classList.add('paused');
        document.querySelector('.live-label').textContent = "Recording Paused";
    } else {
        indicator.classList.remove('paused');
        document.querySelector('.live-label').textContent = "Recording Live...";
    }
}

function updatePauseButtonUI() {
    const btn = document.getElementById('pauseBtn');
    const icon = btn.querySelector('.btn-icon');

    if (isPaused) {
        btn.innerHTML = '<span class="btn-icon">▶</span> Resume';
        btn.classList.add('pulse'); // Optional visual cue
    } else {
        btn.innerHTML = '<span class="btn-icon">⏸</span> Pause';
        btn.classList.remove('pulse');
    }
}

async function stopRecording() {
    if (processor && input) {
        input.disconnect();
        processor.disconnect();
    }
    if (globalStream) {
        globalStream.getTracks().forEach(track => track.stop());
    }
    if (audioContext) {
        audioContext.close();
    }

    document.getElementById('recordingIndicator').classList.add('hidden');
    document.getElementById('startBtn').disabled = false;
    document.getElementById('pauseBtn').disabled = true;
    document.getElementById('stopBtn').disabled = true;

    // Reset pause state
    isPaused = false;
    updatePauseButtonUI();

    // Finalize
    const statusDiv = document.getElementById('liveText');
    statusDiv.textContent += " [Finalizing...]";

    try {
        const res = await fetch('/api/stop-live', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ session_id: sessionId })
        });
        const data = await res.json();

        if (data.error) {
            statusDiv.textContent += " Error: " + data.error;
        } else {
            statusDiv.textContent += " [Done]";
            document.getElementById('finalTranscript').value = data.transcript;
            document.getElementById('clinicalNote').value = data.clinical_note;
        }
    } catch (e) {
        console.error("Stop failed", e);
    }

    sessionId = null;
}

function downloadPDF() {
    const { jsPDF } = window.jspdf;
    const doc = new jsPDF();

    const title = "Clinical Note - AI Scribe";
    const noteContent = document.getElementById('clinicalNote').value;

    if (!noteContent) {
        alert("No clinical note generated yet to download.");
        return;
    }

    doc.setFont("helvetica", "bold");
    doc.setFontSize(20);
    doc.text(title, 20, 20);

    doc.setFont("helvetica", "normal");
    doc.setFontSize(12);

    const splitText = doc.splitTextToSize(noteContent, 170);
    doc.text(splitText, 20, 40);

    doc.save("Clinical_Note.pdf");
}

// Add event listener for file selection to update UI
document.addEventListener('DOMContentLoaded', () => {
    const fileInput = document.getElementById('fileInput');
    // The label wraps the input, but we want the span inside the label corresponding to this input
    // Structure: <label ...> <span>Choose File</span> <input ...> </label>
    const fileLabel = document.querySelector('label[for="fileInput"] span');

    if (fileInput && fileLabel) {
        fileInput.addEventListener('change', function () {
            if (this.files && this.files.length > 0) {
                // Truncate if too long (optional, but good for UI)
                let fileName = this.files[0].name;
                if (fileName.length > 25) {
                    fileName = fileName.substring(0, 22) + "...";
                }
                fileLabel.textContent = fileName;
                // Add a class to indicate selection if needed for styling
                fileLabel.parentElement.classList.add('file-selected');
            } else {
                fileLabel.textContent = "Choose File";
                fileLabel.parentElement.classList.remove('file-selected');
            }
        });
    }
});
