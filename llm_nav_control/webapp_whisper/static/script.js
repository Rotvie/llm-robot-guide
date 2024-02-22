function sendCommand(commandText) {
    // Check if commandText contains [ or (
    if (commandText.includes('[') || commandText.includes('(')) {
        console.error('Invalid command: commandText contains forbidden characters [ or (');
        // Optionally, provide feedback to the user that the command was not sent
        // alert('Invalid command: commandText contains forbidden characters [ or (');
        return; // Exit the function without sending the POST request
    }

    var xhr = new XMLHttpRequest();
    var url = "http://localhost:5000/llm-robot-control";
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
    var data = JSON.stringify({ text_command: commandText });
    xhr.send(data);
}

