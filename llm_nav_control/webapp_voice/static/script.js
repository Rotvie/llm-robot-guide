document.addEventListener('DOMContentLoaded', function() {
    document.getElementById("commandForm").addEventListener("submit", function(event) {
        event.preventDefault(); // Prevent the form from submitting through the HTML form action
        sendCommand();
    });

    // Voice Recognition setup
    var recognition = new (window.SpeechRecognition || window.webkitSpeechRecognition)();
    recognition.continuous = true;
    recognition.interimResults = true;
    recognition.lang = 'en-US';

    // Start Button
    document.getElementById("startBtn").addEventListener("click", function() {
        recognition.start();
    });

    // Stop Button
    document.getElementById("stopBtn").addEventListener("click", function() {
        recognition.stop();
    });

    // On result event for speech recognition
    recognition.onresult = function(event) {
        var transcript = '';
        for (var i = event.resultIndex; i < event.results.length; ++i) {
            transcript += event.results[i][0].transcript;
        }
        document.getElementById("transcript").innerText = transcript;
        document.getElementById("text_command").value = transcript; // Optionally update the text command input
    };

    // On speech end, stop recognition
    recognition.onspeechend = function() {
        recognition.stop();
    };

    // On recognition stop, send the command
    recognition.onend = function() {
        // Only send command if there's transcribed text
        if(document.getElementById("transcript").innerText.trim().length > 0) {
            sendCommand();
        }
    };

    // Handle recognition errors (optional)
    recognition.onerror = function(event) {
        console.error("Recognition error: ", event.error);
    };
});

function sendCommand() {
    var xhr = new XMLHttpRequest();
    var url = "http://0.0.0.0:5000/llm-robot-control"; 
    xhr.open("POST", url, true);
    xhr.setRequestHeader("Content-Type", "application/json");
    xhr.onload = function () {
        if (xhr.status >= 200 && xhr.status < 300) {
            var json = JSON.parse(xhr.responseText);
            console.log(json.text); // Or display it in the UI
            //alert("Response: " + json.text); // Simple feedback
        } else {
            console.error("Request failed with status: " + xhr.status);
            //alert("An error occurred: " + xhr.statusText); // Provide feedback for the error
        }
    };
    xhr.onerror = function () {
        console.error("Request failed to reach the server.");
        alert("An error occurred: the request failed to reach the server."); // Provide feedback for the network error
    };
    var data = JSON.stringify({"text_command": document.getElementById("text_command").value});
    xhr.send(data);
}

