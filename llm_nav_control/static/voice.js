// Transcribe speech with the browser's Web Speech API and send it as a command.
document.addEventListener("DOMContentLoaded", () => {
    const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    const transcript = document.getElementById("transcript");
    if (!Recognition) {
        transcript.textContent = "This browser has no speech recognition. Try Chrome.";
        return;
    }
    const recognition = new Recognition();
    recognition.continuous = true;
    recognition.interimResults = true;
    recognition.lang = "en-US";

    document.getElementById("startBtn").addEventListener("click", () => {
        transcript.textContent = "";
        recognition.start();
    });
    document.getElementById("stopBtn").addEventListener("click", () => recognition.stop());

    recognition.onresult = (event) => {
        let text = "";
        for (let i = event.resultIndex; i < event.results.length; ++i) {
            text += event.results[i][0].transcript;
        }
        transcript.textContent = text;
        document.getElementById("text_command").value = text;
    };
    recognition.onspeechend = () => recognition.stop();
    recognition.onend = () => {
        const text = transcript.textContent.trim();
        if (text) sendCommand(text);
    };
    recognition.onerror = (event) => console.error("Recognition error:", event.error);
});
