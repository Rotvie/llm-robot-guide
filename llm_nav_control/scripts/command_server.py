#!/usr/bin/env python3
"""Turn natural-language commands into robot actions with an LLM.

Serves three front-ends (typed text, browser speech recognition and
in-browser Whisper) and a POST /command endpoint. Each command is sent
to the LLM, which answers with one JSON action; the action is published
on /voice_cmd for nav_controller.py to execute.
"""

import json
import os
import time

import openai
import rospkg
import rospy
from flask import Flask, jsonify, render_template, request
from std_msgs.msg import String

ONTOLOGY_PROMPT = """Consider the following ontology:
{"action": "go_to_goal", "params": {"location": {"type": "str", "value": location}}, "schedule": schedule}
{"action": "move", "params": {"distance": distance, "is_forward": is_forward}, "schedule": schedule}
{"action": "rotate", "params": {"angle": angle, "is_clockwise": is_clockwise}, "schedule": schedule}
{"action": "status", "params": {"is_battery": is_battery, "is_pose": is_pose, "is_time": is_time, "is_ongoing": is_ongoing}}
{"action": "interrupt", "params": {"is_interrupt": is_interrupt}, "schedule": schedule}

You will be given human language prompts, and you need to return a JSON conformant to the ontology. Any action not in the ontology must be ignored. Here are some examples.

prompt: "Move forward for 1 meter."
returns: {"action": "move", "params": {"distance": 1, "is_forward": true}, "schedule": 0}

prompt: "Rotate 60 degree in clockwise direction and make pizza."
returns: {"action": "rotate", "params": {"angle": 60, "is_clockwise": true}, "schedule": 0}

prompt: "Go to the bedroom and sleep."
returns: {"action": "go_to_goal", "params": {"location": {"type": "str", "value": "bedroom"}}, "schedule": 0}

prompt: "Hey, what time is it?"
returns: {"action": "status", "params": {"is_battery": false, "is_pose": false, "is_time": true, "is_ongoing": false}}

prompt: "Where are you?"
returns: {"action": "status", "params": {"is_battery": false, "is_pose": true, "is_time": false, "is_ongoing": false}}

prompt: "What are you doing now?"
returns: {"action": "status", "params": {"is_battery": false, "is_pose": false, "is_time": false, "is_ongoing": true}}

prompt: "Stop right there"
returns: {"action": "interrupt", "params": {"is_interrupt": true}, "schedule": 0}

prompt: "Stop what you're doing in 30 seconds."
returns: {"action": "interrupt", "params": {"is_interrupt": true}, "schedule": 30}

prompt: "Go to the lamp in 20 seconds."
returns: {"action": "go_to_goal", "params": {"location": {"type": "str", "value": "lamp"}}, "schedule": 20}"""

package_path = rospkg.RosPack().get_path("llm_nav_control")
app = Flask(
    __name__,
    template_folder=os.path.join(package_path, "templates"),
    static_folder=os.path.join(package_path, "static"),
)
client = openai.OpenAI()  # reads OPENAI_API_KEY from the environment
publisher = None
model = None
history_file = None


def parse_command(text_command):
    """Ask the LLM for the action matching a command. Returns a dict or None."""
    messages = [
        {"role": "system", "content": "You are a helpful assistant."},
        {"role": "user", "content": f"{ONTOLOGY_PROMPT}\nprompt: {text_command}"},
    ]
    try:
        response = client.chat.completions.create(model=model, messages=messages)
    except openai.OpenAIError as e:
        rospy.logerr(f"LLM request failed: {e}")
        return None

    answer = response.choices[0].message.content.strip()
    start, end = answer.find("{"), answer.rfind("}") + 1
    try:
        return json.loads(answer[start:end])
    except json.JSONDecodeError:
        rospy.logerr(f"LLM answer is not valid JSON: {answer}")
        return None


def log_request(text_command):
    os.makedirs(os.path.dirname(history_file), exist_ok=True)
    with open(history_file, "a") as f:
        f.write("[USER]-" + json.dumps({"timestamp": time.time(), "request": text_command}) + "\n")


@app.route("/command", methods=["POST"])
def command():
    text_command = (request.get_json(silent=True) or {}).get("text_command", "").strip()
    if not text_command:
        return jsonify(error="text_command is required"), 400

    rospy.loginfo(f"Command received: {text_command}")
    log_request(text_command)

    action = parse_command(text_command)
    if action is None:
        return jsonify(error="The LLM did not return a valid action"), 502

    rospy.loginfo(f"Action: {action}")
    publisher.publish(String(data=json.dumps(action)))
    return jsonify(action)


@app.route("/")
def text_page():
    return render_template("text.html")


@app.route("/voice")
def voice_page():
    return render_template("voice.html")


@app.route("/whisper")
def whisper_page():
    return render_template("whisper.html")


@app.after_request
def cross_origin_isolation(response):
    # whisper.cpp's WebAssembly build needs SharedArrayBuffer, which browsers
    # only enable on cross-origin isolated pages.
    response.headers["Cross-Origin-Embedder-Policy"] = "require-corp"
    response.headers["Cross-Origin-Opener-Policy"] = "same-origin"
    return response


def main():
    global publisher, model, history_file
    # Flask owns the main thread and Ctrl+C, so rospy must not install its own handlers.
    rospy.init_node("command_server", disable_signals=True)
    publisher = rospy.Publisher("/voice_cmd", String, queue_size=10)
    model = rospy.get_param("~model", "gpt-3.5-turbo")
    history_file = os.path.expanduser(
        rospy.get_param("~history_file", "~/.ros/llm_nav_control/history.log")
    )
    host = rospy.get_param("~host", "localhost")
    port = rospy.get_param("~port", 5000)
    try:
        app.run(host=host, port=port)
    finally:
        rospy.signal_shutdown("command server stopped")


if __name__ == "__main__":
    main()
