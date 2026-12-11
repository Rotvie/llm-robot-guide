// Send a command to the server, which asks the LLM and publishes the action.
function sendCommand(text) {
    const status = document.getElementById("status");
    if (status) status.textContent = "Sending…";
    return fetch("/command", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({text_command: text}),
    })
        .then((r) => r.json().then((body) => ({ok: r.ok, body})))
        .then(({ok, body}) => {
            const message = ok ? JSON.stringify(body) : body.error;
            if (status) status.textContent = message;
            console.log(message);
        })
        .catch((err) => {
            if (status) status.textContent = "Could not reach the server.";
            console.error(err);
        });
}

document.addEventListener("DOMContentLoaded", () => {
    const form = document.getElementById("commandForm");
    if (!form) return;
    form.addEventListener("submit", (event) => {
        event.preventDefault();
        sendCommand(document.getElementById("text_command").value);
    });
});
