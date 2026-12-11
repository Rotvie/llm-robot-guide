document.addEventListener('DOMContentLoaded', function() {
    document.getElementById("commandForm").addEventListener("submit", function(event) {
        event.preventDefault(); // Prevent the form from submitting through the HTML form action
        sendCommand();
    });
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

